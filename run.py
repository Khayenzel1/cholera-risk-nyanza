"""Nyanza cholera risk mapping, end to end.

    python run.py              # fetch covariates (cached), build the risk map, write outputs
    python run.py --refresh    # recompute the covariates in Earth Engine
    python run.py --offline    # re-run the analysis from the cache only (no Earth Engine)
"""

import argparse
import csv
import json
import os
import sys
from pathlib import Path

import numpy as np
from dotenv import load_dotenv

from cholera import config, plots, risk, sample, webmap, zones

ROOT = Path(__file__).resolve().parent
OUT = ROOT / 'outputs'
CACHE = OUT / 'cache' / 'covariates.npz'


def load_covariates(refresh, offline, project):
    if offline or (CACHE.exists() and not refresh):
        if not CACHE.exists():
            sys.exit('No cached covariates yet; run once without --offline.')
        with np.load(CACHE) as data:
            return {k: data[k] for k in data.files}
    from cholera import gee
    try:
        gee.initialize(project, os.getenv('EE_SERVICE_ACCOUNT'), os.getenv('EE_KEY_FILE'))
    except gee.EarthEngineSetupError as exc:
        sys.exit(str(exc))
    print('Computing covariates in Earth Engine (about a minute)...')
    return sample.cached_fetch(lambda: gee.covariates(ROOT / 'data' / 'nyanza_facilities.csv'),
                               config.BOUNDS, config.RES_DEG, CACHE, refresh=True)


def main():
    load_dotenv(ROOT / '.env')
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--project', help='Google Cloud project ID (default: EE_PROJECT)')
    p.add_argument('--refresh', action='store_true')
    p.add_argument('--offline', action='store_true')
    args = p.parse_args()

    bands = risk.derive(load_covariates(args.refresh, args.offline, args.project or os.getenv('EE_PROJECT')))

    county_lbl, county_names = zones.rasterise(zones.load('nyanza_counties'), 'county')
    const_feats = zones.load('nyanza_constituencies')
    const_lbl, const_names = zones.rasterise(const_feats, 'constituency')
    const_county = {f['properties']['constituency']: f['properties']['county'] for f in const_feats}

    lake = bands['water_frac'] >= config.OPEN_WATER_FRACTION
    land = (county_lbl >= 0) & ~lake
    population = np.where(land, bands['population'], 0.0)

    weights, cons = risk.ahp_weights()
    layers = risk.criteria_layers(bands, land)
    index = risk.combine(layers, weights, land)
    cls, edges = risk.classify(index, land)
    print(f'AHP consistency ratio {cons["cr"]:.3f} (limit {config.CR_MAX}); '
          f'{land.sum():,} land cells; {population.sum():,.0f} people')

    print(f'Sensitivity analysis: {config.MC_RUNS} weight perturbations...')
    std, mc = risk.sensitivity(layers, weights, land, const_lbl, const_names, population)

    ranking = risk.zone_stats(index, cls, population, const_lbl, const_names)
    for r in ranking:
        r['county'] = const_county[r['name']]
        r.update(mc[r['name']])
    ranking.sort(key=lambda r: -r['risk_pop_weighted'])
    for i, r in enumerate(ranking, 1):
        r['rank'] = i
    county_stats = risk.zone_stats(index, cls, population, county_lbl, county_names)
    county_stats.sort(key=lambda r: -r['risk_pop_weighted'])

    write_tables(ranking, county_stats, weights, cons, edges, population, cls, land)

    plots.covariate_panel(layers, weights, land, lake, OUT / 'maps' / 'criteria.png')
    plots.risk_map(index, lake, OUT / 'maps' / 'risk_index.png')
    plots.class_map(cls, lake, OUT / 'maps' / 'risk_classes.png')
    plots.uncertainty_map(std, lake, OUT / 'maps' / 'weight_uncertainty.png')
    plots.overview(cls, lake, weights, ranking, OUT / 'overview.png')
    webmap.build(index, cls, ranking, OUT / 'risk_map.html')

    print(f'\nOutputs in {OUT}\n')
    print(f'{"#":>3} {"Constituency":<20}{"County":<10}{"Risk":>7}{"People":>11}{"High risk":>11}{"Top10":>7}')
    for r in ranking[:12]:
        print(f'{r["rank"]:>3} {r["name"]:<20}{r["county"]:<10}{r["risk_pop_weighted"]:>7.3f}'
              f'{r["population"]:>11,.0f}{r["people_high_risk"]:>11,.0f}{r["top_n_share"] * 100:>6.0f}%')


def write_tables(ranking, county_stats, weights, cons, edges, population, cls, land):
    OUT.mkdir(parents=True, exist_ok=True)
    cols = ['rank', 'name', 'county', 'risk_pop_weighted', 'risk_mean', 'population',
            'people_high_risk', 'top_n_share', 'median_rank', 'rank_p05', 'rank_p95']
    with open(OUT / 'constituency_ranking.csv', 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['rank', 'constituency', 'county', 'risk_pop_weighted', 'risk_mean', 'population',
                    'people_high_risk', f'share_runs_top{config.TOP_N}', 'median_rank_mc',
                    'rank_p05_mc', 'rank_p95_mc'])
        for r in ranking:
            w.writerow([_fmt(r[c]) for c in cols])
    with open(OUT / 'county_summary.csv', 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['county', 'risk_pop_weighted', 'risk_mean', 'population', 'people_high_risk'])
        for r in county_stats:
            w.writerow([r['name'], _fmt(r['risk_pop_weighted']), _fmt(r['risk_mean']),
                        _fmt(r['population']), _fmt(r['people_high_risk'])])
    pop_by_class = {name: round(float(population[(cls == i) & land].sum()))
                    for i, name in enumerate(config.RISK_CLASSES)}
    with open(OUT / 'model.json', 'w', encoding='utf-8') as f:
        json.dump({
            'criteria': [{'key': c[0], 'raw_band': c[1], 'label': c[2], 'rule': list(c[3]),
                          'log10': c[4], 'weight': round(float(weights[c[0]]), 4), 'rationale': c[5]}
                         for c in config.CRITERIA],
            'ahp': {k: round(float(v), 4) for k, v in cons.items()},
            'class_breaks': [round(float(e), 4) for e in edges],
            'population_by_class': pop_by_class,
            'sensitivity': {'runs': config.MC_RUNS, 'spread': config.MC_SPREAD, 'top_n': config.TOP_N},
            'grid': {'bounds': config.BOUNDS, 'res_deg': config.RES_DEG},
        }, f, indent=2)


def _fmt(v):
    if isinstance(v, float):
        return round(v, 4) if abs(v) < 100 else round(v)
    return v


if __name__ == '__main__':
    main()
