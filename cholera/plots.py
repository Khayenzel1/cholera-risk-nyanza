"""Static maps and charts (matplotlib), styled for a dark page."""

from pathlib import Path

import matplotlib

matplotlib.use('Agg')

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.colors import BoundaryNorm, ListedColormap, Normalize  # noqa: E402

from . import config, zones  # noqa: E402

BG = '#0b0f12'
PANEL = '#121a1f'
INK = '#e8eef0'
MUTED = '#8a9aa3'
LAKE = '#123642'

RISK_CMAP = plt.get_cmap('inferno')
CLASS_COLOURS = ['#2b3a67', '#3f7f93', '#e6c35c', '#f0843c', '#d7263d']
CLASS_CMAP = ListedColormap(CLASS_COLOURS)
CLASS_NORM = BoundaryNorm(np.arange(-0.5, 5.5, 1), CLASS_CMAP.N)
EXTENT = (config.BOUNDS[0], config.BOUNDS[2], config.BOUNDS[1], config.BOUNDS[3])


def _style():
    plt.rcParams.update({
        'figure.facecolor': BG, 'axes.facecolor': BG, 'savefig.facecolor': BG,
        'text.color': INK, 'axes.labelcolor': MUTED, 'axes.edgecolor': '#24323a',
        'xtick.color': MUTED, 'ytick.color': MUTED, 'font.size': 9, 'font.family': 'DejaVu Sans',
    })


def _rings(features):
    for f in features:
        g = f['geometry']
        for poly in ([g['coordinates']] if g['type'] == 'Polygon' else g['coordinates']):
            yield np.asarray(poly[0])


def _base(ax, lake, counties=True, constituencies=False, labels=False):
    ax.imshow(np.where(lake, 1.0, np.nan), extent=EXTENT, cmap=ListedColormap([LAKE]),
              interpolation='nearest', zorder=0)
    if constituencies:
        for r in _rings(zones.load('nyanza_constituencies')):
            ax.plot(r[:, 0], r[:, 1], color=INK, lw=0.25, alpha=0.35, zorder=3)
    if counties:
        feats = zones.load('nyanza_counties')
        for r in _rings(feats):
            ax.plot(r[:, 0], r[:, 1], color=INK, lw=0.8, alpha=0.8, zorder=4)
        if labels:
            for f in feats:
                r = max(_rings([f]), key=len)
                ax.text(r[:, 0].mean(), r[:, 1].mean(), f['properties']['county'], fontsize=8,
                        color=INK, ha='center', va='center', weight='bold', zorder=5,
                        bbox=dict(boxstyle='round,pad=0.2', fc=BG, ec='none', alpha=0.55))
    ax.set_xlim(EXTENT[0], EXTENT[1])
    ax.set_ylim(EXTENT[2], EXTENT[3])
    ax.set_xticks([])
    ax.set_yticks([])
    ax.set_aspect('equal')
    for s in ax.spines.values():
        s.set_visible(False)


def _credit():
    return ('Data: JRC Global Surface Water, MERIT Hydro, Global Flood Database, CHIRPS, ERA5-Land, '
            'WorldPop, VIIRS, MAP friction surface, KMHFL, geoBoundaries. Processed in Google Earth Engine.')


def _save(fig, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path)
    plt.close(fig)


def covariate_panel(layers, weights, land, lake, path):
    """Each standardised criterion, with its AHP weight."""
    _style()
    fig, axes = plt.subplots(3, 3, figsize=(10, 11.2), dpi=170)
    for ax, (key, _band, label, *_rest) in zip(axes.ravel(), config.CRITERIA):
        im = ax.imshow(np.where(land, layers[key], np.nan), extent=EXTENT, cmap='magma',
                       norm=Normalize(0, 1), interpolation='nearest', zorder=1)
        _base(ax, lake)
        ax.set_title(f'{label}\nweight {weights[key] * 100:.0f}%', fontsize=9, color=INK, loc='left')
    cax = fig.add_axes([0.25, 0.07, 0.5, 0.012])
    cb = fig.colorbar(im, cax=cax, orientation='horizontal')
    cb.set_label('Standardised: 0 = least favourable for cholera, 1 = most', color=MUTED)
    cb.outline.set_visible(False)
    fig.suptitle('Nyanza cholera risk: the nine criteria', fontsize=14, weight='bold', x=0.02, ha='left')
    fig.text(0.02, 0.012, _credit(), fontsize=5.5, color=MUTED)
    fig.subplots_adjust(left=0.02, right=0.98, top=0.92, bottom=0.11, hspace=0.25, wspace=0.05)
    _save(fig, path)


def risk_map(risk, lake, path, title='Cholera risk index'):
    _style()
    fig = plt.figure(figsize=(8, 8.4), dpi=200)
    ax = fig.add_axes([0.02, 0.05, 0.82, 0.86])
    im = ax.imshow(risk, extent=EXTENT, cmap=RISK_CMAP, interpolation='nearest', zorder=1)
    _base(ax, lake, constituencies=True, labels=True)
    cax = fig.add_axes([0.86, 0.2, 0.025, 0.55])
    cb = fig.colorbar(im, cax=cax)
    cb.set_label('Relative risk index (higher = conditions more favourable)', color=MUTED)
    cb.outline.set_visible(False)
    fig.text(0.02, 0.945, title, fontsize=14, weight='bold')
    fig.text(0.02, 0.012, _credit(), fontsize=4.8, color=MUTED)
    _save(fig, path)


def class_map(cls, lake, path):
    _style()
    fig = plt.figure(figsize=(8, 8.4), dpi=200)
    ax = fig.add_axes([0.02, 0.05, 0.82, 0.86])
    ax.imshow(np.where(cls >= 0, cls, np.nan), extent=EXTENT, cmap=CLASS_CMAP, norm=CLASS_NORM,
              interpolation='nearest', zorder=1)
    _base(ax, lake, constituencies=True, labels=True)
    for i, (name, colour) in enumerate(zip(config.RISK_CLASSES, CLASS_COLOURS)):
        y = 0.70 - i * 0.045
        fig.patches.append(plt.Rectangle((0.855, y), 0.025, 0.03, color=colour, transform=fig.transFigure))
        fig.text(0.89, y + 0.007, name, fontsize=8)
    fig.text(0.855, 0.75, 'Risk class\n(quintiles of land)', fontsize=8, color=MUTED)
    fig.text(0.02, 0.945, 'Cholera risk classes', fontsize=14, weight='bold')
    fig.text(0.02, 0.012, _credit(), fontsize=4.8, color=MUTED)
    _save(fig, path)


def uncertainty_map(std, lake, path):
    _style()
    fig = plt.figure(figsize=(8, 8.4), dpi=200)
    ax = fig.add_axes([0.02, 0.05, 0.82, 0.86])
    im = ax.imshow(std, extent=EXTENT, cmap='viridis', interpolation='nearest', zorder=1)
    _base(ax, lake, labels=True)
    cax = fig.add_axes([0.86, 0.2, 0.025, 0.55])
    cb = fig.colorbar(im, cax=cax)
    cb.set_label(f'Std. dev. of risk index across {config.MC_RUNS} weight perturbations', color=MUTED)
    cb.outline.set_visible(False)
    fig.text(0.02, 0.945, 'How much the risk depends on the weights', fontsize=14, weight='bold')
    fig.text(0.02, 0.012, _credit(), fontsize=4.8, color=MUTED)
    _save(fig, path)


def overview(cls, lake, weights, ranking, path):
    """16:9 panel: risk classes, AHP weights, and the constituencies most at risk."""
    _style()
    fig = plt.figure(figsize=(12.8, 7.2), dpi=150)
    fig.text(0.02, 0.945, 'Where conditions favour cholera in Nyanza', fontsize=18, weight='bold')
    fig.text(0.02, 0.905, 'AHP weighted overlay of nine water, climate, settlement and health-access '
             'criteria, ~550 m grid, with a 1,000-run weight sensitivity analysis', fontsize=9, color=MUTED)

    ax = fig.add_axes([0.0, 0.05, 0.47, 0.83])
    ax.imshow(np.where(cls >= 0, cls, np.nan), extent=EXTENT, cmap=CLASS_CMAP, norm=CLASS_NORM,
              interpolation='nearest', zorder=1)
    _base(ax, lake, constituencies=True, labels=True)
    for i, (name, colour) in enumerate(zip(config.RISK_CLASSES[::-1], CLASS_COLOURS[::-1])):
        y = 0.30 - i * 0.04
        fig.patches.append(plt.Rectangle((0.385, y), 0.014, 0.025, color=colour, transform=fig.transFigure))
        fig.text(0.403, y + 0.006, name, fontsize=8.5)
    fig.text(0.385, 0.345, 'Risk class', fontsize=8.5, color=MUTED)
    ax.text(34.0, -1.33, 'Lake Victoria', fontsize=8, color='#6f9aa8', style='italic')

    wx = fig.add_axes([0.63, 0.55, 0.12, 0.31])
    labels = {c[0]: c[2] for c in config.CRITERIA}
    keys = list(weights)[::-1]
    wx.barh([labels[k] for k in keys], [weights[k] * 100 for k in keys], color='#f0843c', height=0.65)
    wx.set_title('AHP criterion weights (%)', fontsize=10, loc='right', color=INK)
    wx.tick_params(labelsize=7.5)
    for s_ in ('top', 'right'):
        wx.spines[s_].set_visible(False)

    top = ranking[:config.TOP_N][::-1]
    rx = fig.add_axes([0.63, 0.10, 0.12, 0.36])
    rx.barh([f"{r['name']} ({r['county']})" for r in top], [r['risk_pop_weighted'] for r in top],
            color='#d7263d', height=0.65)
    lo = min(r['risk_pop_weighted'] for r in top)
    rx.set_xlim(lo * 0.9, max(r['risk_pop_weighted'] for r in top) * 1.02)
    rx.set_title(f'Top {config.TOP_N} constituencies, population-weighted risk', fontsize=10,
                 loc='right', color=INK)
    rx.tick_params(labelsize=7.5)
    for s_ in ('top', 'right'):
        rx.spines[s_].set_visible(False)
    tx = fig.add_axes([0.77, 0.10, 0.21, 0.36])
    tx.axis('off')
    tx.set_ylim(-0.5, len(top) - 0.5)
    tx.set_xlim(0, 1)
    tx.text(0.0, len(top) - 0.1, 'people at\nhigh risk', fontsize=7.5, color=MUTED, va='bottom')
    tx.text(0.48, len(top) - 0.1, f'stays top {config.TOP_N}\nunder re-weighting', fontsize=7.5,
            color=MUTED, va='bottom')
    for y, r in enumerate(top):
        tx.text(0.0, y, f"{r['people_high_risk']:,.0f}", va='center', fontsize=8.5)
        tx.text(0.48, y, f"{r['top_n_share'] * 100:.0f}%", va='center', fontsize=8.5,
                color=INK if r['top_n_share'] >= 0.9 else MUTED)

    fig.text(0.77, 0.86, 'How to read this', fontsize=10, weight='bold', va='top')
    fig.text(0.77, 0.82, 'A relative index of where environmental\nand social conditions favour cholera\n'
             'transmission. Not a map of cases: no\ncase data were used to build or\nvalidate it.\n\n'
             f'"High risk" = the top two quintile classes.\nRe-weighting: {config.MC_RUNS} runs, each AHP\n'
             f'weight scaled by up to \u00b1{config.MC_SPREAD * 100:.0f}%.', fontsize=8.2, color=MUTED,
             va='top', linespacing=1.4)
    fig.text(0.02, 0.015, _credit(), fontsize=5.6, color=MUTED)
    _save(fig, path)
