# Fuel Route Optimizer PRD

Python backend for optimizing truck fuel stops while keeping each route request
inside a maximum of three external API calls.

## Product Goal

Given a start and destination, return a truck route, recommended diesel fuel
stops, and estimated fuel cost. Fuel prices must come from the provided local
CSV, not from a runtime station or price API.

## Hard Constraints

- Route request budget: at most three external API calls.
- Truck range: 500 miles per full tank.
- Fuel economy assumption: 10 miles per gallon unless the request overrides it.
- Station and price data source: `fuel-prices-for-be-assessment.csv`.
- Runtime station lookup must be local SQLite queries only.
- Assignment scope is US stations only.

## Data Findings

The supplied CSV has 8,151 station rows with these useful columns:

- `OPIS Truckstop ID`
- `Truckstop Name`
- `Address`
- `City`
- `State`
- `Rack ID`
- `Retail Price`

The file does not contain latitude or longitude. The `Address` values are often
highway-exit descriptions, for example `I-44, EXIT 283 & US-69`, so normal
street-address geocoding is unreliable and too slow at this scale.

Additional cleanup requirements from the CSV analysis:

- 620 rows are Canadian stations with province codes `AB`, `BC`, `MB`, `NB`,
  `NS`, `ON`, `QC`, `SK`, and `YT`; filter them out during loading.
- 2,091 rows share duplicate OPIS IDs; de-duplicate on
  `(opis_id, city, state)` during loading so duplicate station listings do not
  bias price lookup.

## Data Loading Plan

Day 1 depends on getting station coordinates into SQLite. Do this before
building more routing behavior.

Update `scripts/load_fuel_prices.py` and `fuel_optimizer/db.py` so the load step:

1. Reads `fuel-prices-for-be-assessment.csv`.
2. Filters non-US station rows by state/province code and logs the filtered
   Canadian count.
3. De-duplicates rows by `(OPIS Truckstop ID, City, State)` and logs the dropped
   duplicate count.
4. Loads a free US city coordinate dataset, such as SimpleMaps `uscities.csv`.
5. Builds a `(city, state) -> (lat, lng)` lookup.
6. Assigns each station the matching city centroid coordinates at load time.
7. Logs loaded rows, matched coordinate rows, and unmatched city/state rows.
8. Fails loudly or exits non-zero if too many US stations remain without
   coordinates, because downstream spatial lookup depends on this.

City-centroid accuracy is acceptable for this assignment. It can be off by about
10-15 miles, but route waypoint searches use a broader radius, so this is a
practical fit for 50-80 km station searches.

Do not geocode all 8,151 stations through OpenRouteService or another API. That
would be slow, rate-limited, and outside the spirit of the local-station-data
constraint.

Expected loader command:

```bash
python3 scripts/load_fuel_prices.py \
  --csv fuel-prices-for-be-assessment.csv \
  --cities uscities.csv \
  --db fuel_stations.sqlite3 \
  --reload
```

## Runtime Architecture

`fuel_optimizer/api.py`

- Exposes `GET /health`.
- Exposes `POST /route/optimize`.
- Enforces that a usable station database exists before optimizing.
- Reports station coordinate coverage in the health payload.

`fuel_optimizer/routing.py`

- Uses OpenRouteService for route calculation.
- Uses external geocoding only for user-provided text start/end inputs.
- Keeps each request within `ApiCallBudget(max_calls=3)`.

`fuel_optimizer/db.py`

- Owns SQLite schema and CSV import.
- Must store `lat` and `lng` populated from city centroids.
- Provides `cheapest_stations_near()` for local radius-based station lookup.

`fuel_optimizer/optimizer.py`

- Converts route geometry into mileage checkpoints.
- Searches for candidate stations around route waypoints.
- Chooses low-price stations that keep the trip within tank range.
- Calculates gallons and estimated cost.

## Route Request Strategy

Coordinate input uses one external API call:

- OpenRouteService route call.

Text input uses up to three external API calls:

- Start geocode.
- End geocode.
- OpenRouteService route call.

Fuel station lookup and price comparison are always local SQLite operations.

## Implementation Priority

Day 1:

- Replace API-based station geocoding in `scripts/load_fuel_prices.py` with
  city-centroid lookup.
- Add US-only filtering and duplicate handling in `fuel_optimizer/db.py`.
- Add tests that prove Canadian rows are filtered, `(opis_id, city, state)`
  duplicates collapse, and known city/state rows receive coordinates.
- Verify `/health` reports a non-zero `stations_with_coordinates` count.

Day 2:

- Tune route waypoint spacing and search radius for centroid coordinates.
- Keep search radius configurable, with 50-80 km as the practical range.
- Improve optimizer tests around long routes and sparse station coverage.

Day 3:

- Validate API responses end to end.
- Add clear error responses for missing city coordinates or station gaps.
- Document setup and assumptions for the reviewer.

## Setup

```bash
python3 scripts/load_fuel_prices.py \
  --csv fuel-prices-for-be-assessment.csv \
  --cities uscities.csv \
  --db fuel_stations.sqlite3 \
  --reload
export ORS_API_KEY=your_openrouteservice_key
python3 -m fuel_optimizer.api
```

Health check:

```bash
curl http://127.0.0.1:8000/health
```

Optimize a coordinate-based route:

```bash
curl -X POST http://127.0.0.1:8000/route/optimize \
  -H 'Content-Type: application/json' \
  -d '{
    "start": {"lat": 34.0522, "lng": -118.2437},
    "end": {"lat": 36.1699, "lng": -115.1398},
    "search_radius_miles": 40
  }'
```

## Tests

```bash
python3 -m unittest discover -s tests
```
# Fuel_Route_Optimizer
# Fuel_Route_Optimizer
# Fuel_Route_Optimizer
# Fuel_Route
# Fuel_Route
