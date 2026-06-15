# Fuel Route Optimizer — Implemented Features

This document describes all features implemented in the repository, how they work, the assumptions made, and where to find the responsible code.

**Project Overview**
- **Purpose**: Provide a local, offline-capable service that returns an optimized truck route with recommended diesel fuel stops and estimated fuel cost while keeping external API calls within a strict budget.
- **Primary inputs**: Start and end (coordinates or text), optional fuel model parameters (MPG, tank range, reserve miles, search radius).
- **Primary outputs**: Route summary, list of recommended fuel stops, fuel consumption and cost estimates, and API call usage.

**Core Implementation Summary**
- **API server**: Minimal HTTP server exposing health and route optimization endpoints. See [fuel_optimizer/api.py](fuel_optimizer/api.py).
- **Data loader and DB**: CSV loading, US-only filtering, duplicate collapse, city-centroid coordinate assignment, and SQLite storage. See [scripts/load_fuel_prices.py](scripts/load_fuel_prices.py) and [fuel_optimizer/db.py](fuel_optimizer/db.py).
- **Routing clients**: OpenRouteService client (primary) with a call-budget wrapper and an OSRM client fallback. See [fuel_optimizer/routing.py](fuel_optimizer/routing.py).
- **Optimization engine**: Converts polyline to mileage checkpoints, probes for candidate stations around route waypoints, chooses cheapest stations that keep trip within tank constraints, and computes gallons and cost. See [fuel_optimizer/optimizer.py](fuel_optimizer/optimizer.py) and [fuel_optimizer/geo.py](fuel_optimizer/geo.py).
- **Frontend**: Single-file static UI to call the API, display health, route summary, stops, and response JSON. See [frontend/index.html](frontend/index.html).
- **Tests**: Unit tests covering CSV loading/cleanup, DB queries, and optimizer behavior. See [tests/test_db.py](tests/test_db.py) and [tests/test_optimizer.py](tests/test_optimizer.py).

**Detailed Features**
- **Health check endpoint**: 
  - **Path**: `GET /health`.
  - **Behavior**: Reports whether the station DB exists and counters: total stations, stations with coordinates, stations missing coordinates (derived via SQLite). Implemented in [fuel_optimizer/api.py](fuel_optimizer/api.py).

- **Optimize route endpoint**:
  - **Path**: `POST /route/optimize`.
  - **Inputs accepted**: coordinate objects (`{"lat":.., "lng":..}`) or text strings for start/end; optional model overrides (`tank_range_miles`, `reserve_miles`, `search_radius_miles`, `miles_per_gallon`); optional `db_path` to point at a different SQLite DB.
  - **External API budget enforcement**: All external calls (geocode + route) are counted and constrained by `ApiCallBudget(max_calls=3)`. See [fuel_optimizer/routing.py](fuel_optimizer/routing.py) and usage in [fuel_optimizer/api.py](fuel_optimizer/api.py).
  - **Route calculation**: Uses OpenRouteService via `OpenRouteServiceClient.route()` to obtain a route polyline and distance; geocoding of text inputs is also through ORS `geocode()` when necessary. Implemented in [fuel_optimizer/routing.py](fuel_optimizer/routing.py).
  - **Local station lookup**: The optimizer uses a local `cheapest_stations_near()` SQLite query to find candidate stations within a configurable radius; no runtime external station queries. See [fuel_optimizer/db.py](fuel_optimizer/db.py) and how it is invoked in [fuel_optimizer/api.py](fuel_optimizer/api.py).
  - **Response**: JSON structure containing route miles, api_calls_used, total fuel cost, total gallons, assumptions (tank range, search radius) and a `fuel_stops` list with station metadata and per-stop cost/gallons. Serialization handled in [fuel_optimizer/api.py](fuel_optimizer/api.py).

- **CSV Loader and Data Cleaning**:
  - **US-only filtering**: Rows with Canadian province codes are filtered out during load. See `CANADIAN_PROVINCE_CODES` and filtering logic in [fuel_optimizer/db.py](fuel_optimizer/db.py).
  - **Duplicate collapse**: Duplicates are de-duplicated on `(OPIS Truckstop ID, City, State)` and counted/dropped during load. Implemented in `load_csv_with_stats()` in [fuel_optimizer/db.py](fuel_optimizer/db.py).
  - **City-centroid coordinate assignment**: The loader can accept a city coordinate CSV (like `uscities.csv`) and map `(city, state)` -> `(lat, lng)` to assign station coordinates. See `_load_city_coordinates()` and use in [fuel_optimizer/db.py](fuel_optimizer/db.py) and the CLI wrapper [scripts/load_fuel_prices.py](scripts/load_fuel_prices.py).
  - **Load-time statistics and checks**: Loader reports counts for rows loaded, Canadian rows filtered, duplicate rows dropped, matched coordinates, missing coordinates, and a preview of unmatched city/state pairs. The loader exits non-zero if too high a fraction of stations lack coordinates; configurable via `--max-missing-coordinate-ratio`. See [scripts/load_fuel_prices.py](scripts/load_fuel_prices.py).

- **SQLite schema and queries**:
  - **Schema**: `fuel_stations` table with fields: `id, opis_id, name, address, city, state, rack_id, retail_price, lat, lng` and indices on `(lat, lng)` and `(retail_price)`. Schema creation in `init_schema()` in [fuel_optimizer/db.py](fuel_optimizer/db.py).
  - **Spatial query approach**: `cheapest_stations_near()` performs a bounding-box prefilter using degree deltas, then uses haversine distance to filter to the precise radius and sorts by price and distance. Implemented in [fuel_optimizer/db.py](fuel_optimizer/db.py).

- **Routing and API budget**:
  - **ApiCallBudget**: Wrapper that counts external requests and raises if `max_calls` exceeded. Used by ORS and OSRM clients to ensure the three-call limit. See [fuel_optimizer/routing.py](fuel_optimizer/routing.py).
  - **Clients**: `OpenRouteServiceClient` (primary) that requires `ORS_API_KEY` and returns a `Route` with polyline and distance; `OsrmClient` available as a lower-dependency route provider. See [fuel_optimizer/routing.py](fuel_optimizer/routing.py).

- **Optimization algorithm and assumptions**:
  - **Fuel model**: Defaults: tank range = 500 miles, reserve = 50 miles, usable_range = tank_range - reserve, MPG = 10 mpg. These are configurable per-request. Defaults are enforced in [fuel_optimizer/optimizer.py](fuel_optimizer/optimizer.py) and used by the API in [fuel_optimizer/api.py](fuel_optimizer/api.py).
  - **Waypointing and mileage**: `route_points_with_mileage()` converts a polyline into `RoutePoint`s with cumulative mile offsets. Interpolation at arbitrary mile markers is available via `interpolate_at_mile()` to probe candidate station positions. See [fuel_optimizer/geo.py](fuel_optimizer/geo.py).
  - **Stop selection**: The optimizer advances along the route in usable-range increments, probing backward and slightly forward to find a mile with at least one candidate station within the search radius. The station chosen is the cheapest returned by the local lookup. Core logic lives in [fuel_optimizer/optimizer.py](fuel_optimizer/optimizer.py).
  - **Cost calculation**: For each stop the gallons required are computed from the distance to the next purchase point divided by MPG; stop cost = gallons * retail_price. The `FuelPlan` aggregates total cost and total estimated gallons.
  - **Errors and edge cases**: The optimizer raises `LookupError` when no station with coordinates is found within the search radius near a target mile; the API returns clear 400 responses on such errors. See tests in [tests/test_optimizer.py](tests/test_optimizer.py).

- **Frontend UI**:
  - **Single-page static UI**: Provides health display, form to enter start/end coordinates or use defaults, fuel-model inputs (MPG, tank range, reserve, search radius), and a button to call `POST /route/optimize`. Implemented in [frontend/index.html](frontend/index.html).
  - **Visuals and result rendering**: Route preview (illustrative), metrics panel (route miles, fuel cost, gallons, API calls), table of stops with per-stop price/detour/gallons/cost, and raw JSON viewer. Frontend handles errors gracefully and refreshes health after operations.

- **CLI/Loader script**:
  - **`scripts/load_fuel_prices.py`**: Thin CLI wrapper to initialize DB, optionally reload from CSV, print load statistics, and enforce coordinate-missing thresholds. See [scripts/load_fuel_prices.py](scripts/load_fuel_prices.py).

- **Unit Tests**:
  - **DB tests**: Validate CSV loading behavior, US-only filtering behavior, duplicate collapse, city-centroid matching, and `cheapest_stations_near()` correctness. See [tests/test_db.py](tests/test_db.py).
  - **Optimizer tests**: Validate no-stop short routes, selecting cheapest station, and raising when no stations are available. See [tests/test_optimizer.py](tests/test_optimizer.py).

**Assumptions & Constraints Enforced**
- External API call limit: At most 3 calls per request (enforced by `ApiCallBudget`).
- Station and price data source: Local CSV; runtime station lookup uses only the local SQLite DB.
- City-centroid coordinates are considered acceptable approximations for stations lacking lat/lng in the dataset.
- Default truck parameters: 500-mile tank, 50-mile reserve, 10 MPG are used unless overridden per-request.

**How to Run Locally (quick)**
1. Load station DB (example):

```bash
python3 scripts/load_fuel_prices.py \
  --csv fuel-prices-for-be-assessment.csv \
  --cities uscities.csv \
  --db fuel_stations.sqlite3 \
  --reload
```

2. Set ORS API key and start server:

```bash
export ORS_API_KEY=your_openrouteservice_key
python3 -m fuel_optimizer.api
```

3. Health check:

```bash
curl http://127.0.0.1:8000/health
```

4. Example optimize (coordinates):

```bash
curl -X POST http://127.0.0.1:8000/route/optimize \
  -H 'Content-Type: application/json' \
  -d '{"start":{"lat":34.0522,"lng":-118.2437},"end":{"lat":36.1699,"lng":-115.1398},"search_radius_miles":40}'
```

**Where to look for relevant code**
- API server: [fuel_optimizer/api.py](fuel_optimizer/api.py)
- DB + loader: [fuel_optimizer/db.py](fuel_optimizer/db.py), [scripts/load_fuel_prices.py](scripts/load_fuel_prices.py)
- Routing clients and budget: [fuel_optimizer/routing.py](fuel_optimizer/routing.py)
- Optimization logic: [fuel_optimizer/optimizer.py](fuel_optimizer/optimizer.py)
- Geometry helpers: [fuel_optimizer/geo.py](fuel_optimizer/geo.py)
- Frontend: [frontend/index.html](frontend/index.html)
- Tests: [tests/test_db.py](tests/test_db.py), [tests/test_optimizer.py](tests/test_optimizer.py)

**Next recommended actions**
- Run `python3 -m unittest discover -s tests` to validate current behavior.
- If you plan to demo, ensure `fuel_stations.sqlite3` is populated with coordinates and set `ORS_API_KEY`.
- Optionally: add more end-to-end tests and tune waypoint spacing/search radius for long routes.

---

Document generated from repository code and tests.
