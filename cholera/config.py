"""Study area, grid, covariates, standardisation rules and AHP judgements.

Everything a reviewer might want to question or change lives here.
"""

# Nyanza's six counties, with a small margin. Cells outside the counties are
# masked locally, so the margin only keeps distance calculations honest at
# the edges.
BOUNDS = (33.88, -1.42, 35.38, 0.35)  # west, south, east, north (degrees)
RES_DEG = 0.005                        # ~550 m
COUNTIES = ['Kisumu', 'Siaya', 'Homa Bay', 'Migori', 'Kisii', 'Nyamira']

# Long-term climate window and the year for population and night lights.
CLIMATE_YEARS = (2015, 2024)
POPULATION_YEAR = 2024
LIGHTS_YEAR = 2024

# --- Earth Engine datasets -------------------------------------------------
SURFACE_WATER = 'JRC/GSW1_4/GlobalSurfaceWater'          # 30 m, 1984-2021
MERIT_HYDRO = 'MERIT/Hydro/v1_0_1'                        # 90 m elevation, upstream area
FLOODS = 'GLOBAL_FLOOD_DB/MODIS_EVENTS/V1'               # 913 mapped flood events, 2000-2018
CHIRPS = 'UCSB-CHG/CHIRPS/PENTAD'                         # 5 km rainfall
ERA5_LAND = 'ECMWF/ERA5_LAND/MONTHLY_AGGR'                # 11 km temperature
WORLDPOP = 'WorldPop/GP/100m/R2025A/v1/pop'               # 100 m population
WORLDPOP_RES_DEG = 3 / 3600
VIIRS = 'NOAA/VIIRS/DNB/ANNUAL_V22'                       # 500 m night-time lights
FRICTION = 'projects/malariaatlasproject/assets/accessibility/friction_surface/2019_v5_1_walking_only'

WATER_OCCURRENCE_MIN = 25   # % of months water was seen: counts as surface water
OPEN_WATER_FRACTION = 0.5   # cells at least this wet are lake, not land, and are masked
LAKE_MIN_KM2 = 5            # open-water bodies at least this big count as lakes (Victoria, Kanyaboli, Sare)
HAND_FLOOD_M = 10           # height above nearest drainage: 0 m = fully flood-prone, >= this = not
RIVER_UPSTREAM_KM2 = 100    # MERIT upstream area at which a channel counts as a river

# --- Criteria ----------------------------------------------------------------
# Order matters: it is the order of the AHP matrix below.
# Standardisation turns each raw covariate into 0 (least favourable for
# cholera) .. 1 (most favourable), with a linear ramp between two points:
#   ('decreasing', a, b): 1 at <= a, 0 at >= b   (e.g. distance: nearer = riskier)
#   ('increasing', a, b): 0 at <= a, 1 at >= b
#   ('increasing_pct', p_lo, p_hi): ramp between those percentiles of the
#       study area, for covariates with no natural threshold
# `log10` applies before the ramp.
CRITERIA = [
    # key, raw band, label, rule, log10, rationale
    ('water', 'dist_lake_m', 'Near Lake Victoria or another lake', ('decreasing', 0, 5000), False,
     'Lake Victoria beaches and fishing camps are recurring outbreak sites; untreated lake water is a main transmission route.'),
    ('flood', 'flood_hazard', 'Flood-prone ground', ('increasing', 0, 1), False,
     'Floods overwhelm latrines and contaminate wells, and Nyanza outbreaks often follow them. '
     'Low height above the nearest drainage (MERIT HAND), raised to 1 wherever the Global Flood Database recorded a flood.'),
    ('deprivation', 'lights', 'Low night-time light (poverty proxy)', ('decreasing', 0.5, 6), False,
     'Poorer areas have less piped water and safe sanitation; night-time light is a widely used proxy where survey data are coarse.'),
    ('density', 'pop_density', 'Population density', ('increasing', 1.5, 3.5), True,
     'Crowding speeds faecal-oral spread, especially in informal settlements; ramp from ~30 to ~3,000 people/km².'),
    ('rain', 'rain_mm', 'Annual rainfall', ('increasing_pct', 5, 95), False,
     'Heavy rain washes faecal matter into water sources.'),
    ('access', 'travel_min', 'Walking time to a health facility', ('increasing', 0, 90), False,
     'Remote communities are treated later, so cases are more likely to die and to spread.'),
    ('river', 'dist_river_m', 'Near a river or small water body', ('decreasing', 0, 3000), False,
     'Rivers, ponds and dams are used for drinking and washing and carry contamination downstream.'),
    ('temperature', 'temp_c', 'Air temperature', ('increasing_pct', 5, 95), False,
     'Vibrio cholerae survives and multiplies faster in warmer water.'),
    ('wetness', 'twi', 'Topographic wetness', ('increasing_pct', 5, 95), False,
     'Low, wet ground holds standing water and is where floodwater collects.'),
]

# --- AHP pairwise judgements (Saaty 1-9 scale) ------------------------------
# Upper triangle only, row criterion vs column criterion, in CRITERIA order.
# 1 = equally important, 3 = moderately more, 5 = strongly more,
# 7 = very strongly more, 9 = extremely more; 2/4/6/8 in between.
# The lower triangle is filled with reciprocals. Change a judgement and the
# weights, and the consistency ratio, are recomputed on the next run.
AHP_UPPER = [
    # flood depr dens rain acc  river temp wet
    [2,    3,   4,   5,   5,   6,    7,   7],   # water
    [      2,   3,   4,   5,   5,    6,   7],   # flood
    [           2,   3,   4,   5,    5,   6],   # deprivation
    [                2,   3,   4,    5,   5],   # density
    [                     2,   3,    4,   5],   # rain
    [                          2,    3,   4],   # access
    [                                2,   3],   # river
    [                                     2],   # temperature
]
CR_MAX = 0.10  # Saaty's limit for acceptable consistency

# --- Sensitivity analysis ----------------------------------------------------
MC_RUNS = 1000          # weight perturbations
MC_SPREAD = 0.30        # each weight scaled by U(1 - spread, 1 + spread), then renormalised
TOP_N = 10              # report how often each constituency ranks in the top N
SEED = 42

RISK_CLASSES = ['Very low', 'Low', 'Moderate', 'High', 'Very high']  # quintiles of land cells
