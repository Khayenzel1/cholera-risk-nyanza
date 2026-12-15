"""Standardise covariates, combine them with AHP weights, classify, and test
how much the result depends on the weights. Pure NumPy."""

import numpy as np
from scipy import ndimage
from scipy.ndimage import distance_transform_edt

from . import ahp, config


def distance_m(mask, bounds=config.BOUNDS, res=config.RES_DEG):
    """Euclidean distance (m) from each cell centre to the nearest masked cell."""
    lat0 = np.radians((bounds[1] + bounds[3]) / 2)
    dy = res * 110_574.0
    dx = res * 111_320.0 * np.cos(lat0)
    m = np.asarray(mask) > 0
    if not m.any():
        return np.full(m.shape, np.inf)
    return distance_transform_edt(~m, sampling=(dy, dx))


def large_water(water_frac, bounds=config.BOUNDS, res=config.RES_DEG):
    """Open-water cells belonging to a water body of at least LAKE_MIN_KM2."""
    wet = water_frac >= config.OPEN_WATER_FRACTION
    lab, n = ndimage.label(wet)
    if n == 0:
        return wet
    lat0 = np.radians((bounds[1] + bounds[3]) / 2)
    cell_km2 = (res * 110.574) * (res * 111.320 * np.cos(lat0))
    sizes = ndimage.sum(wet, lab, index=np.arange(1, n + 1)) * cell_km2
    keep = np.concatenate([[False], sizes >= config.LAKE_MIN_KM2])
    return keep[lab]


def derive(bands):
    """Add the covariates computed locally: distances, and the flood hazard."""
    bands = dict(bands)
    lakes = large_water(bands['water_frac'])
    bands['dist_lake_m'] = distance_m(lakes)
    small_water = (bands['water_cell'] > 0) & ~lakes
    bands['dist_river_m'] = distance_m((bands['river_cell'] > 0) | small_water)
    hand = np.clip((config.HAND_FLOOD_M - bands['hand_m']) / config.HAND_FLOOD_M, 0, 1)
    bands['flood_hazard'] = np.where(bands['flood_events'] > 0, 1.0, hand)
    return bands


def standardise(raw, rule, log10=False, land=None):
    """Map a raw covariate grid to 0..1 favourability for cholera."""
    x = np.asarray(raw, dtype=float)
    if log10:
        x = np.log10(np.maximum(x, 1e-6))
    kind, a, b = rule
    if kind == 'increasing_pct':
        ref = x[land] if land is not None else x[np.isfinite(x)]
        a, b = np.nanpercentile(ref, [a, b])
        kind = 'increasing'
    if b == a:
        return np.zeros_like(x)
    if kind == 'increasing':
        s = (x - a) / (b - a)
    elif kind == 'decreasing':
        s = (b - x) / (b - a)
    else:
        raise ValueError(f'unknown rule {kind}')
    return np.clip(s, 0.0, 1.0)


def criteria_layers(bands, land):
    """{key: standardised grid} for every criterion in config order."""
    layers = {}
    for key, band, _label, rule, log10, _why in config.CRITERIA:
        layers[key] = standardise(bands[band], rule, log10, land)
    return layers


def ahp_weights():
    a = ahp.matrix_from_upper(config.AHP_UPPER)
    w, lam, ci, cr = ahp.weights(a)
    if cr > config.CR_MAX:
        raise ValueError(f'AHP judgements are inconsistent: CR = {cr:.3f} > {config.CR_MAX}. '
                         'Revise AHP_UPPER in cholera/config.py.')
    keys = [c[0] for c in config.CRITERIA]
    return dict(zip(keys, w)), {'lambda_max': lam, 'ci': ci, 'cr': cr}


def combine(layers, weights, land):
    """Weighted linear combination; NaN outside the land mask."""
    stack = np.stack([layers[k] for k in weights])
    w = np.array([weights[k] for k in weights])[:, None, None]
    risk = (stack * w).sum(axis=0) / w.sum()
    return np.where(land, risk, np.nan)


def classify(risk, land, n=len(config.RISK_CLASSES)):
    """Quantile classes over land cells: 0 (very low) .. n-1 (very high), -1 off land."""
    edges = np.nanpercentile(risk[land], np.linspace(0, 100, n + 1)[1:-1])
    cls = np.digitize(risk, edges)
    return np.where(land, cls, -1), edges


def zone_stats(risk, cls, population, labels, names):
    """Per-zone mean risk, population, and people in the High + Very high classes."""
    out = []
    high = cls >= len(config.RISK_CLASSES) - 2
    for i, name in enumerate(names):
        m = (labels == i) & np.isfinite(risk)
        if not m.any():
            continue
        pop = population[m]
        pop_total = float(pop.sum())
        out.append({
            'name': name,
            'risk_mean': float(np.nanmean(risk[m])),
            'risk_pop_weighted': float((risk[m] * pop).sum() / pop_total) if pop_total else float('nan'),
            'population': pop_total,
            'people_high_risk': float(pop[high[m]].sum()),
        })
    return out


def sensitivity(layers, weights, land, labels, names, population,
                runs=config.MC_RUNS, spread=config.MC_SPREAD, top_n=config.TOP_N, seed=config.SEED):
    """Monte Carlo weight perturbation.

    Each run scales every weight by U(1-spread, 1+spread) and renormalises.
    Returns the per-cell standard deviation of the risk index and, per zone,
    the share of runs in which it ranked in the top N by population-weighted
    risk, plus its median rank.
    """
    rng = np.random.default_rng(seed)
    keys = list(weights)
    base = np.array([weights[k] for k in keys])
    stack = np.stack([layers[k] for k in keys])
    flat = stack.reshape(len(keys), -1)

    zone_idx = [np.flatnonzero(((labels == i) & land).ravel()) for i in range(len(names))]
    pop_flat = population.ravel()
    zone_pop = [pop_flat[ix] for ix in zone_idx]

    s1 = np.zeros(flat.shape[1])
    s2 = np.zeros(flat.shape[1])
    top_counts = np.zeros(len(names))
    ranks = np.zeros((runs, len(names)))
    for r in range(runs):
        w = base * rng.uniform(1 - spread, 1 + spread, size=base.size)
        w = w / w.sum()
        risk = w @ flat
        s1 += risk
        s2 += risk * risk
        score = np.array([
            (risk[ix] * p).sum() / p.sum() if p.sum() > 0 else -np.inf
            for ix, p in zip(zone_idx, zone_pop)
        ])
        order = np.argsort(-score)
        rank = np.empty(len(names))
        rank[order] = np.arange(1, len(names) + 1)
        ranks[r] = rank
        top_counts[order[:top_n]] += 1

    mean = s1 / runs
    std = np.sqrt(np.maximum(s2 / runs - mean * mean, 0)).reshape(land.shape)
    std = np.where(land, std, np.nan)
    per_zone = {
        name: {'top_n_share': top_counts[i] / runs, 'median_rank': float(np.median(ranks[:, i])),
               'rank_p05': float(np.percentile(ranks[:, i], 5)),
               'rank_p95': float(np.percentile(ranks[:, i], 95))}
        for i, name in enumerate(names)
    }
    return std, per_zone
