# Cholera risk mapping for Nyanza, Kenya

Where do environmental and social conditions favour cholera transmission in the six
counties of the former Nyanza Province (Kisumu, Siaya, Homa Bay, Migori, Kisii, Nyamira)?

This is a multi-criteria **weighted overlay** model:
- Nine covariates from Google Earth Engine are put on a ~550 m grid and standardised to a 0–1 scale.
- They are weighted with the **Analytic Hierarchy Process (AHP)**.
- The result is tested with a 1,000-run **weight sensitivity analysis**.
- Risk is summarised for all 42 constituencies and 6 counties, and for the people living in each.

![Overview](outputs/overview.png)

> **What this map is, and is not.** It is a relative index of *conditions* known to favour
> cholera. It is not a map of cases or of incidence. No case data were used to build, weight or
> validate it. Use it to prioritise surveillance, WASH investment and outbreak preparedness;
> validate it against line-list data before using it for anything more.

## Method

### 1. Covariates (Earth Engine → one ~550 m grid)

| Group | Criterion | Source | Raw measure |
|---|---|---|---|
| Water & flooding | Near Lake Victoria or another lake | JRC Global Surface Water 1.4 | distance to open-water bodies ≥ 5 km² |
| Water & flooding | Flood-prone ground | MERIT Hydro HAND + Global Flood Database | 0–10 m height above nearest drainage, set to 1 where a flood was mapped (2000–2018) |
| Water & flooding | Near a river or small water body | MERIT Hydro, JRC GSW | distance to channels draining ≥ 100 km², ponds and dams |
| Water & flooding | Topographic wetness | MERIT Hydro | ln(catchment area / tan slope) |
| Climate | Annual rainfall | CHIRPS pentad | mean annual total, 2015–2024 |
| Climate | Air temperature | ERA5-Land monthly | mean 2 m temperature, 2015–2024 |
| Population & settlement | Population density | WorldPop R2025A (2024) | people per km² |
| Population & settlement | Low night-time light (poverty proxy) | VIIRS DNB annual (2024) | average radiance |
| Health access | Walking time to a health facility | MAP walking-only friction surface 2019 + 1,650 general-care facilities from the Kenya Master Health Facility List | cost-distance, minutes |

Distances are computed locally from Earth Engine water and river masks, using an exact
Euclidean distance transform. Population is aggregated from 100 m by area-weighted mean ×
pixel count, so totals are preserved: 6.93 million people on Nyanza's land cells.

### 2. Standardisation

Each covariate is turned into 0 (least favourable for cholera) … 1 (most favourable) with a
linear ramp. Where a known threshold exists it is used: for example, 1 at the shoreline falling
to 0 at 5 km from a lake, and 0 to 90 minutes' walk. Rainfall, temperature and wetness have no
natural threshold, so they are ramped between their 5th and 95th percentiles in the study area.
Density is ramped on a log scale (30 → 3,000 people/km²). Every rule, with its rationale, is in
[`cholera/config.py`](cholera/config.py).

### 3. AHP weights

Pairwise judgements on Saaty's 1–9 scale are in `AHP_UPPER` in the config. They follow the
cholera literature for the Lake Victoria basin: lakeshore proximity and flooding first,
deprivation and crowding next, then climate, access and terrain. Weights are the principal
eigenvector of the pairwise matrix:

| Criterion | Weight |
|---|---|
| Near Lake Victoria or another lake | 30.0% |
| Flood-prone ground | 21.9% |
| Low night-time light | 15.5% |
| Population density | 10.9% |
| Annual rainfall | 7.7% |
| Walking time to a health facility | 5.4% |
| Near a river or small water body | 3.8% |
| Air temperature | 2.7% |
| Topographic wetness | 2.1% |

λmax = 9.51, CI = 0.064, **CR = 0.044**, below Saaty's 0.10 limit. The pipeline refuses to run
if an edit to the judgements pushes CR above 0.10.

### 4. Risk index, classes and population at risk

The risk index is the weighted linear combination of the nine standardised layers. Land cells
are split into quintile classes (Very low → Very high). Constituencies are ranked by
population-weighted risk, and "people at high risk" counts residents of the top two classes.

### 5. Sensitivity analysis

In each of 1,000 Monte Carlo runs, every AHP weight is scaled by a random factor in
U(0.7, 1.3) and the weights are renormalised. The outputs are:
- the per-cell standard deviation of the index (`maps/weight_uncertainty.png`);
- for each constituency, the share of runs it stays in the top 10, its median rank and its 5–95% rank range.

## Results

Highest population-weighted risk, by constituency:

| # | Constituency | County | Risk | Population | People at high risk | Runs in top 10 |
|---|---|---|---|---|---|---|
| 1 | Suba North | Homa Bay | 0.519 | 132,247 | 119,429 | 100% |
| 2 | Rarieda | Siaya | 0.458 | 169,287 | 143,123 | 100% |
| 3 | Karachuonyo | Homa Bay | 0.450 | 185,289 | 154,166 | 100% |
| 4 | Suba South | Homa Bay | 0.431 | 134,577 | 80,209 | 100% |
| 5 | Nyando | Kisumu | 0.429 | 179,189 | 139,350 | 100% |
| 6 | Bondo | Siaya | 0.422 | 227,915 | 165,428 | 100% |
| 7 | Homa Bay Town | Homa Bay | 0.418 | 139,041 | 88,830 | 100% |
| 8 | Kisumu East | Kisumu | 0.399 | 276,670 | 221,299 | 78% |
| 9 | Kisumu Central | Kisumu | 0.391 | 184,579 | 123,906 | 64% |
| 10 | Seme | Kisumu | 0.389 | 143,816 | 79,300 | 79% |

- **Robust top seven.** Seven constituencies stay in the top 10 under every weighting tested, and Suba North ranks first in all 1,000 runs. All seven are on the Lake Victoria shore or the flood-prone Kano plains (Nyando).
- **Kisumu city depends on the weights.** Kisumu East and Central rank high because of density and the gulf shore. They drop out of the top 10 when density or lake weights are lowered (rank range 4–19).
- **By county.** Homa Bay, Kisumu and Siaya have similar risk (0.38–0.39) and together hold 2.07 million people in the top two classes. Kisii and Nyamira, in the highlands away from the lake, are lowest: under 45,000 people in high-risk areas between them.
- **By class.** 2.26 million people (33% of Nyanza) live in High or Very high risk cells.

Full tables are in `outputs/constituency_ranking.csv`, `outputs/county_summary.csv` and
`outputs/model.json`. An interactive map, `outputs/risk_map.html`, has popups for each constituency.

| Criteria | Risk classes | Weight uncertainty |
|---|---|---|
| ![](outputs/maps/criteria.png) | ![](outputs/maps/risk_classes.png) | ![](outputs/maps/weight_uncertainty.png) |

## Limitations

- **No validation against cases.** The weights are expert judgements informed by the literature, not fitted to data. The natural next step is to compare the index with Ministry of Health line lists or IDSR data (e.g. AUC against outbreak locations), or to replace AHP with a fitted model.
- **Proxies.**
  - Night-time light stands in for poverty and lack of safe water and sanitation. It reads almost all rural areas as equally deprived.
  - WASH coverage itself (improved water, sanitation) is not mapped at this resolution. DHS / KNBS census indicators at sub-county level would be a better deprivation layer.
- **Flood data.**
  - The Global Flood Database misses floods under cloud and small events, which is why it is combined with HAND terrain.
  - HAND marks low ground near every channel, including some that rarely flood.
- **Health access.** The facility list is the KMHFL as cleaned in the GeoQuad Health Access project. Facility capacity and cholera treatment readiness are not considered.
- **Static climate.** Rainfall and temperature are 10-year means, so this is a baseline risk map, not a seasonal forecast.
- **Boundaries.** geoBoundaries ADM2 units are 2013 constituencies (42 in Nyanza). The county polygons extend into the lake; open-water cells are excluded from all statistics.
- **Scale.** At ~550 m, small fishing beaches and informal settlements are blended with their surroundings.

## Run it

```bash
python -m venv venv
venv\Scripts\activate          # Windows; source venv/bin/activate elsewhere
pip install -r requirements.txt
earthengine authenticate       # once
copy .env.example .env         # then set EE_PROJECT to your Google Cloud project
python run.py                  # ~1 minute in Earth Engine, then cached
python run.py --offline        # re-run the analysis from the cache, e.g. after editing weights
python -m unittest -v          # offline tests: AHP, standardisation, distances, sensitivity
```

To rebuild the boundary and facility files in `data/` from the GeoQuad Health Access project:
`python scripts/prepare_data.py <path-to-health-tracker>`.

### Changing the model

Everything is in [`cholera/config.py`](cholera/config.py):
- standardisation thresholds;
- AHP judgements (the CR is rechecked on each run);
- grid resolution, climate window, Monte Carlo settings.

Weights and thresholds take effect with `--offline`. Changing datasets or the grid needs `--refresh`.

## Project layout

```
cholera/config.py   study area, datasets, criteria rules, AHP judgements
cholera/gee.py      Earth Engine: all covariates on one grid
cholera/sample.py   computePixels download + .npz cache
cholera/ahp.py      eigenvector weights and consistency ratio
cholera/risk.py     distances, flood hazard, standardisation, overlay, classes, sensitivity
cholera/zones.py    rasterise counties / constituencies
cholera/plots.py    static maps;  cholera/webmap.py  interactive map
run.py              end-to-end CLI
```

## Data credits

- JRC Global Surface Water (Pekel et al., 2016)
- MERIT Hydro (Yamazaki et al., 2019)
- Global Flood Database (Tellman et al., 2021)
- CHIRPS (Funk et al., 2015)
- ERA5-Land (Copernicus C3S)
- WorldPop (R2025A)
- VIIRS DNB annual composites (Elvidge et al., 2021)
- Malaria Atlas Project friction surface (Weiss et al., 2020)
- Kenya Master Health Facility List
- geoBoundaries (Runfola et al., 2020)
