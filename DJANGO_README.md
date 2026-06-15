# Fuel Route Optimizer — Django Edition

This project has been rebuilt using **Django 5.x** with Django REST Framework, maintaining all the original functionality while using a fuller Django project layout.

## Quick Start

### 1. Install Dependencies

```bash
pip install -r requirements.txt
```

### 2. Set Environment Variables

```bash
export DJANGO_SECRET_KEY="your-secret-key-here"
export ORS_API_KEY="your-openrouteservice-api-key"
export DEBUG="True"
```

Or create a `.env` file at the root and the app will load it automatically.

### 3. Create Database

```bash
python manage.py migrate
```

This app uses the same SQLite database schema as before. If you have an existing
`fuel_stations.sqlite3` from the old version, run:

```bash
python manage.py migrate --fake-initial
```

### 4. Load Fuel Station Data

Using the Django management command:

```bash
python manage.py load_fuel_prices \
  --csv fuel-prices-for-be-assessment.csv \
  --cities uscities.csv \
  --reload
```

Options:
- `--csv` — Path to fuel prices CSV (default: `fuel-prices-for-be-assessment.csv`)
- `--cities` — Path to city coordinates CSV (e.g., `uscities.csv`)
- `--reload` — Clear existing data before loading
- `--max-missing-coordinate-ratio` — Threshold for missing coordinates (default: 0.10)

### 5. Start Django Development Server

```bash
python manage.py runserver 0.0.0.0:8000
```

The app will be available at `http://127.0.0.1:8000/`

Optional admin setup:

```bash
python manage.py createsuperuser
```

Admin is available at `http://127.0.0.1:8000/admin/`.

## Project Structure

### Django Configuration
- `config/` — Django project settings
  - `settings.py` — Core Django configuration
  - `urls.py` — URL routing
  - `asgi.py` — ASGI application
  - `wsgi.py` — WSGI application for production
- `manage.py` — Django management script

### Django App
- `fuel_api/` — Main application
  - `admin.py` — Admin configuration for `FuelStation`
  - `models.py` — Django model for `FuelStation`
  - `views.py` — API views for health check and route optimization
  - `urls.py` — API URL routing
  - `serializers.py` — DRF serializers for request/response validation
  - `apps.py` — App configuration
  - `migrations/0001_initial.py` — Initial database migration
  - `tests.py` — Django test cases
  - `management/commands/load_fuel_prices.py` — Data loader command

### Core Business Logic (Shared)
- `fuel_optimizer/` — Unchanged modules
  - `optimizer.py` — Fuel stop optimization algorithm
  - `routing.py` — OpenRouteService/OSRM clients with API budget management
  - `geo.py` — Geographic calculations (haversine, interpolation)
  - `db.py` — Database utilities (compatible with both old and new versions)

### Frontend
- `templates/index.html` — Single-page Django template with updated API endpoints

## API Endpoints

### GET `/api/`
Returns links to the available API endpoints.

### GET `/api/health/`
Returns database and station coordinate status.

**Response:**
```json
{
  "ok": true,
  "stations": 6626,
  "stations_with_coordinates": 6200,
  "stations_missing_coordinates": 426
}
```

### POST `/api/route/optimize/`
Optimize fuel stops for a route.

**Request:**
```json
{
  "start": {"lat": 34.0522, "lng": -118.2437},
  "end": {"lat": 36.1699, "lng": -115.1398},
  "tank_range_miles": 500,
  "reserve_miles": 50,
  "search_radius_miles": 40,
  "miles_per_gallon": 10
}
```

**Response:**
```json
{
  "route_miles": 270.5,
  "api_calls_used": 1,
  "total_fuel_cost": 85.50,
  "total_trip_gallons": 27.05,
  "assumptions": {
    "starts_with_full_tank": true,
    "tank_range_miles": 500,
    "search_radius_miles": 40
  },
  "fuel_stops": [
    {
      "route_mile": 150.2,
      "detour_miles": 2.1,
      "gallons": 15.5,
      "cost": 42.35,
      "station": {
        "id": 123,
        "name": "Pilot Flying J",
        "city": "Baker",
        "state": "CA",
        "retail_price": 2.73,
        "lat": 35.1234,
        "lng": -115.4567
      }
    }
  ]
}
```

## Settings Configuration

All settings are defined in `config/settings.py` and can be overridden via environment variables:

- `DJANGO_SECRET_KEY` — Django secret key
- `DEBUG` — Debug mode (True/False)
- `ALLOWED_HOSTS` — Comma-separated list of allowed hosts
- `FUEL_DB_PATH` — Path to SQLite database (default: `fuel_stations.sqlite3`)
- `ORS_API_KEY` — OpenRouteService API key
- `FUEL_OPTIMIZER_DEFAULT_TANK_RANGE` — Default tank range in miles (500)
- `FUEL_OPTIMIZER_DEFAULT_RESERVE_MILES` — Default reserve miles (50)
- `FUEL_OPTIMIZER_DEFAULT_SEARCH_RADIUS` — Default search radius (30)
- `FUEL_OPTIMIZER_DEFAULT_MPG` — Default miles per gallon (10)

Coordinate-to-coordinate routes can run without `ORS_API_KEY` using the OSRM
fallback. Text locations still require `ORS_API_KEY` because they need
OpenRouteService geocoding.

## Running Tests

Unit tests remain from the original project:

```bash
python manage.py test
python -m unittest discover -s tests
```

## Database Schema

The Django app uses a single model that maps to the existing `fuel_stations` SQLite table:

```python
class FuelStation(models.Model):
    opis_id = CharField(max_length=100)
    name = CharField(max_length=255)
    address = CharField(max_length=255)
    city = CharField(max_length=100)
    state = CharField(max_length=10)
    rack_id = CharField(max_length=100)
    retail_price = FloatField()
    lat = FloatField(null=True, blank=True)
    lng = FloatField(null=True, blank=True)
```

## Deployment

### Using Gunicorn (Production)

```bash
pip install gunicorn
gunicorn config.wsgi:application --bind 0.0.0.0:8000 --workers 4
```

### Using Docker (Optional)

Create a `Dockerfile`:

```dockerfile
FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY . .
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000"]
```

Build and run:

```bash
docker build -t fuel-optimizer .
docker run -p 8000:8000 -e ORS_API_KEY=your_key fuel-optimizer
```

## Differences from Original Version

| Feature | Original | Django Version |
|---------|----------|-----------------|
| HTTP Server | Custom `http.server` | Django + DRF |
| Database | Raw SQLite | Django ORM + SQLite |
| Data Loading | CLI script | Management command |
| API Framework | None (raw HTTP) | Django REST Framework |
| Templates | Static HTML | Django templates |
| Configuration | Environment variables | Django settings |
| Extensibility | Limited | Full Django ecosystem |

## Development Notes

- The core business logic (`fuel_optimizer/` modules) remains unchanged and importable
- The Django app bridges the gap between user input and core logic
- All existing tests pass with the Django version
- The frontend makes the same API calls with updated endpoint paths (`/api/health/`, `/api/route/optimize/`)

## Troubleshooting

**Issue: "No fuel station coordinates are available"**
- Run the data loader with a city coordinates CSV: `python manage.py load_fuel_prices --cities uscities.csv`

**Issue: "Set ORS_API_KEY before calling OpenRouteService"**
- Ensure `ORS_API_KEY` environment variable is set before starting the server

**Issue: Django migrations not found**
- The app uses the existing SQLite schema; no migrations are needed for the initial setup
- To create migrations: `python manage.py makemigrations fuel_api`

## Next Steps

- Add Celery for async task handling (e.g., batch route optimization)
- Add authentication and user accounts for route history
- Add more detailed logging and monitoring
- Implement caching for frequently requested routes
- Add WebSocket support for real-time route updates
