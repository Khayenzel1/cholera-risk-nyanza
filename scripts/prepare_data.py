"""Build the Nyanza boundary and facility files in data/ (run once).

Inputs come from the GeoQuad Health Access project:
    geoBoundaries Kenya ADM1 (counties) and ADM2 (constituencies), and the
    cleaned Kenya Master Health Facility List in its SQLite database.

    python scripts/prepare_data.py C:/Lets_code/health-tracker
"""

import csv
import json
import sqlite3
import sys
from pathlib import Path

from matplotlib.path import Path as MplPath

NYANZA = ['Kisumu', 'Siaya', 'Homa Bay', 'Migori', 'Kisii', 'Nyamira']
OUT = Path(__file__).resolve().parent.parent / 'data'


def polygons(geom):
    return [geom['coordinates']] if geom['type'] == 'Polygon' else geom['coordinates']


def contains(geom, lon, lat):
    for poly in polygons(geom):
        outer, holes = poly[0], poly[1:]
        if MplPath(outer).contains_point((lon, lat)) and not any(
            MplPath(h).contains_point((lon, lat)) for h in holes
        ):
            return True
    return False


def interior_point(geom):
    """A point inside the largest ring (vertex average, nudged inside if needed)."""
    ring = max((p[0] for p in polygons(geom)), key=len)
    lon = sum(p[0] for p in ring) / len(ring)
    lat = sum(p[1] for p in ring) / len(ring)
    if contains(geom, lon, lat):
        return lon, lat
    return ring[len(ring) // 2]


def main(src):
    src = Path(src)
    raw = src / 'data' / 'raw'
    adm1 = json.load(open(raw / 'ken_ADM1.geojson', encoding='utf-8'))
    adm2 = json.load(open(raw / 'ken_ADM2.geojson', encoding='utf-8'))

    counties = [f for f in adm1['features'] if f['properties']['shapeName'] in NYANZA]
    assert len(counties) == 6, [f['properties']['shapeName'] for f in counties]
    for f in counties:
        f['properties'] = {'county': f['properties']['shapeName'], 'source': 'geoBoundaries KEN ADM1'}

    constituencies = []
    for f in adm2['features']:
        lon, lat = interior_point(f['geometry'])
        county = next((c['properties']['county'] for c in counties if contains(c['geometry'], lon, lat)), None)
        if county:
            f['properties'] = {'constituency': f['properties']['shapeName'], 'county': county,
                               'source': 'geoBoundaries KEN ADM2'}
            constituencies.append(f)

    OUT.mkdir(exist_ok=True)
    for name, feats in [('nyanza_counties', counties), ('nyanza_constituencies', constituencies)]:
        with open(OUT / f'{name}.geojson', 'w', encoding='utf-8') as fh:
            json.dump({'type': 'FeatureCollection', 'features': feats}, fh)

    db = sqlite3.connect(src / 'instance' / 'health.db')
    rows = db.execute(
        'SELECT code, name, keph_level, facility_type, owner_group, county, lat, lon '
        'FROM facilities WHERE coord_ok = 1 AND general_care = 1 AND county IN (%s)'
        % ','.join('?' * len(NYANZA)), NYANZA,
    ).fetchall()
    with open(OUT / 'nyanza_facilities.csv', 'w', newline='', encoding='utf-8') as fh:
        w = csv.writer(fh)
        w.writerow(['code', 'name', 'keph_level', 'facility_type', 'owner_group', 'county', 'lat', 'lon'])
        w.writerows(rows)

    per_county = {c: sum(1 for r in constituencies if r['properties']['county'] == c) for c in NYANZA}
    print(f'{len(counties)} counties, {len(constituencies)} constituencies {per_county}, {len(rows)} facilities')


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else 'C:/Lets_code/health-tracker')
