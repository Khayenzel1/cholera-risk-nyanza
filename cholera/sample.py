"""Pull Earth Engine images down as NumPy grids, with an on-disk cache."""

from pathlib import Path

import numpy as np

NODATA = -9999.0


def grid_shape(bounds, res_deg):
    west, south, east, north = bounds
    return round((north - south) / res_deg), round((east - west) / res_deg)


def fetch(image, bounds, res_deg):
    """Compute `image` on a regular lat/lon grid; return {band: 2-D array}.

    Masked pixels come back as NaN. Row 0 is the northern edge.
    """
    import ee  # imported here so the rest of the package works without it

    west, _, _, north = bounds
    height, width = grid_shape(bounds, res_deg)
    request = {
        'expression': image.unmask(NODATA),
        'fileFormat': 'NUMPY_NDARRAY',
        'grid': {
            'dimensions': {'width': width, 'height': height},
            'affineTransform': {
                'scaleX': res_deg, 'shearX': 0, 'translateX': west,
                'shearY': 0, 'scaleY': -res_deg, 'translateY': north,
            },
            'crsCode': 'EPSG:4326',
        },
    }
    raw = ee.data.computePixels(request)
    bands = {}
    for name in raw.dtype.names:
        arr = np.asarray(raw[name], dtype='float64')
        arr[arr <= NODATA + 1] = np.nan
        bands[name] = arr
    return bands


def cached_fetch(image_fn, bounds, res_deg, cache_file, refresh=False):
    """Load bands from `cache_file` if present, else compute with `image_fn()` and save."""
    cache_file = Path(cache_file)
    if cache_file.exists() and not refresh:
        with np.load(cache_file) as data:
            return {k: data[k] for k in data.files}
    bands = fetch(image_fn(), bounds, res_deg)
    cache_file.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(cache_file, **bands)
    return bands
