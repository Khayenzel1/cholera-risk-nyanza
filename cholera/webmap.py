"""Interactive HTML map: risk surface, classes and a constituency layer with popups."""

import json
from pathlib import Path

import folium
import numpy as np
from branca.colormap import LinearColormap

from . import config, plots, zones


def _rgba_continuous(arr, alpha=0.8):
    lo, hi = np.nanpercentile(arr, [1, 99])
    norm = np.clip((np.nan_to_num(arr, nan=lo) - lo) / (hi - lo), 0, 1)
    rgba = plots.RISK_CMAP(norm)
    rgba[..., 3] = np.where(np.isfinite(arr), alpha, 0)
    return (rgba * 255).astype('uint8'), lo, hi


def _rgba_classes(cls, alpha=0.8):
    rgba = plots.CLASS_CMAP(plots.CLASS_NORM(np.where(cls >= 0, cls, 0)))
    rgba[..., 3] = np.where(cls >= 0, alpha, 0)
    return (rgba * 255).astype('uint8')


def build(risk, cls, ranking, out_file):
    w, s, e, n = config.BOUNDS
    m = folium.Map(location=[(s + n) / 2, (w + e) / 2], zoom_start=9, tiles='OpenStreetMap',
                   control_scale=True)
    folium.TileLayer('Esri.WorldImagery', name='Satellite (Esri)').add_to(m)

    img, lo, hi = _rgba_continuous(risk)
    folium.raster_layers.ImageOverlay(img, bounds=[[s, w], [n, e]], mercator_project=True,
                                      name='Risk index').add_to(m)
    folium.raster_layers.ImageOverlay(_rgba_classes(cls), bounds=[[s, w], [n, e]], mercator_project=True,
                                      name='Risk classes (quintiles)', show=False).add_to(m)

    by_name = {r['name']: r for r in ranking}
    feats = zones.load('nyanza_constituencies')
    for f in feats:
        r = by_name.get(f['properties']['constituency'])
        if r:
            f['properties'].update({
                'rank': r['rank'],
                'risk': round(r['risk_pop_weighted'], 3),
                'population': f"{r['population']:,.0f}",
                'high_risk': f"{r['people_high_risk']:,.0f}",
                'top_share': f"{r['top_n_share'] * 100:.0f}%",
            })
    folium.GeoJson(
        {'type': 'FeatureCollection', 'features': feats}, name='Constituencies',
        style_function=lambda _: {'color': '#ffffff', 'weight': 0.8, 'opacity': 0.7, 'fillOpacity': 0},
        highlight_function=lambda _: {'weight': 2.5, 'color': '#ffd166'},
        tooltip=folium.GeoJsonTooltip(
            fields=['constituency', 'county', 'rank', 'risk', 'population', 'high_risk', 'top_share'],
            aliases=['Constituency', 'County', 'Rank (of 42)', 'Population-weighted risk',
                     'Population', 'People in High / Very high', f'Runs in top {config.TOP_N}'],
        ),
    ).add_to(m)

    legend = LinearColormap([plots.RISK_CMAP(x) for x in np.linspace(0, 1, 9)], vmin=lo, vmax=hi,
                            caption='Cholera risk index (relative; not observed cases)')
    legend.add_to(m)
    folium.LayerControl(collapsed=False).add_to(m)
    out_file = Path(out_file)
    out_file.parent.mkdir(parents=True, exist_ok=True)
    m.save(str(out_file))
