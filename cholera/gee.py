"""Earth Engine side: every raw covariate on one grid, in physical units.

Standardisation and weighting happen locally (cholera/risk.py) so they can be
tested offline and changed without recomputing anything in Earth Engine.
"""

import csv

import ee

from . import config


class EarthEngineSetupError(RuntimeError):
    pass


def initialize(project, service_account=None, key_file=None):
    if not project:
        raise EarthEngineSetupError(
            'No Google Cloud project given. Set EE_PROJECT in .env or pass --project.')
    try:
        if service_account and key_file:
            ee.Initialize(ee.ServiceAccountCredentials(service_account, key_file), project=project)
        else:
            ee.Initialize(project=project)
    except Exception as exc:  # the ee client raises several exception types here
        raise EarthEngineSetupError(
            f'Could not connect to Earth Engine with project "{project}": {exc}\n'
            'Run `earthengine authenticate`, or set EE_SERVICE_ACCOUNT and EE_KEY_FILE in .env.'
        ) from exc


def _region():
    w, s, e, n = config.BOUNDS
    return ee.Geometry.Rectangle([w, s, e, n], proj='EPSG:4326', geodesic=False)


def _grid_transform():
    w, _, _, n = config.BOUNDS
    return [config.RES_DEG, 0, w, 0, -config.RES_DEG, n]


def _mean_to_grid(img, max_pixels=4096):
    """Area-weighted mean of a finer image onto the output grid."""
    return (img.reduceResolution(reducer=ee.Reducer.mean(), maxPixels=max_pixels)
            .reproject(crs='EPSG:4326', crsTransform=_grid_transform()))


def _any_to_grid(mask):
    """1 where any part of the grid cell has the feature, else 0.

    Distances are then computed locally (cholera/risk.py) from these masks,
    which is exact and avoids Earth Engine's scale-dependent kernel distance.
    """
    return (mask.unmask(0).reduceResolution(reducer=ee.Reducer.max(), maxPixels=65535)
            .reproject(crs='EPSG:4326', crsTransform=_grid_transform()))


def surface_water():
    occ = ee.Image(config.SURFACE_WATER).select('occurrence').unmask(0)
    return occ.gte(config.WATER_OCCURRENCE_MIN)


def covariates(facilities_csv):
    region = _region()
    y0, y1 = config.CLIMATE_YEARS
    start, end = f'{y0}-01-01', f'{y1 + 1}-01-01'

    water = surface_water()
    water_frac = _mean_to_grid(water.toFloat(), max_pixels=65535).rename('water_frac')
    water_cell = _any_to_grid(water).rename('water_cell')

    merit = ee.Image(config.MERIT_HYDRO)
    upa = merit.select('upa')  # upstream drainage area, km²
    rivers = upa.gte(config.RIVER_UPSTREAM_KM2)
    river_cell = _any_to_grid(rivers).rename('river_cell')

    # Topographic wetness index: ln(a / tan(b)), with a the specific catchment
    # area (m² per m of contour, ~upa / 90 m cell width) and b the slope.
    slope = ee.Terrain.slope(merit.select('elv')).multiply(3.14159265 / 180)
    tan_b = slope.tan().max(0.001)
    twi = upa.multiply(1e6).divide(90).divide(tan_b).log()
    twi = _mean_to_grid(twi).rename('twi')
    hand = _mean_to_grid(merit.select('hnd')).rename('hand_m')

    floods = ee.ImageCollection(config.FLOODS).filterBounds(region)
    perm = floods.select('jrc_perm_water').max().unmask(0)
    flood_proj = floods.first().select('flooded').projection()
    flood_events = (floods.select('flooded').sum().unmask(0)
                    .where(perm.eq(1), 0)
                    .setDefaultProjection(flood_proj))
    flood_events = _mean_to_grid(flood_events.toFloat()).rename('flood_events')

    rain = (ee.ImageCollection(config.CHIRPS).filterDate(start, end).select('precipitation')
            .sum().divide(y1 - y0 + 1).resample('bilinear').rename('rain_mm'))

    temp = (ee.ImageCollection(config.ERA5_LAND).filterDate(start, end).select('temperature_2m')
            .mean().subtract(273.15).resample('bilinear').rename('temp_c'))

    pop = (ee.ImageCollection(config.WORLDPOP)
           .filter(ee.Filter.eq('country', 'KEN'))
           .filter(ee.Filter.eq('year', config.POPULATION_YEAR))
           .first().select('population').unmask(0))
    pop_count = _mean_to_grid(pop).multiply((config.RES_DEG / config.WORLDPOP_RES_DEG) ** 2)
    area_km2 = ee.Image.pixelArea().reproject(crs='EPSG:4326', crsTransform=_grid_transform()).divide(1e6)
    population = pop_count.rename('population')
    pop_density = pop_count.divide(area_km2).rename('pop_density')

    lights = (ee.ImageCollection(config.VIIRS)
              .filterDate(f'{config.LIGHTS_YEAR}-01-01', f'{config.LIGHTS_YEAR + 1}-01-01')
              .first().select('average_masked').unmask(0))
    lights = _mean_to_grid(lights).rename('lights')

    friction = ee.Image(config.FRICTION).select('friction')  # minutes per metre
    sources = ee.Image(0).byte().paint(_facilities(facilities_csv), 1).selfMask()
    travel = (friction.cumulativeCost(source=sources, maxDistance=150000)
              .reproject(crs='EPSG:4326', crsTransform=_grid_transform())
              .rename('travel_min'))

    return (ee.Image.cat([
        water_cell, river_cell, flood_events, hand, twi, rain, temp,
        pop_density, population, lights, travel, water_frac,
    ]).toFloat().clip(region))


def _facilities(path):
    with open(path, encoding='utf-8') as f:
        rows = list(csv.DictReader(f))
    return ee.FeatureCollection([
        ee.Feature(ee.Geometry.Point([float(r['lon']), float(r['lat'])])) for r in rows
    ])
