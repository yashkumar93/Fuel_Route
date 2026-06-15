# Django Setup Instructions

This document provides step-by-step instructions to get the Django version of the Fuel Route Optimizer running.

## Prerequisites

Ensure you have Python 3.9+ installed. Check with:

```bash
python3 --version
```

## Installation Steps

### 1. Navigate to Project Directory

```bash
cd /home/yash/Desktop/assignment
```

### 2. Create Virtual Environment (Recommended)

```bash
python3 -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

### 3. Install Dependencies

```bash
pip install -r requirements.txt
```

This installs:
- Django 5.x
- Django REST Framework 3.14.0+
- requests 2.31+

### 4. Set Environment Variables

Create a `.env` file in the project root or export variables:

```bash
export DJANGO_SECRET_KEY="django-insecure-dev-key-change-in-production"
export ORS_API_KEY="your-openrouteservice-api-key"
export DEBUG="True"
export ALLOWED_HOSTS="127.0.0.1,localhost"
```

### 5. Apply Migrations

For a fresh database:

```bash
python3 manage.py migrate
```

If you are reusing the existing `fuel_stations.sqlite3` file that already
contains a `fuel_stations` table, use:

```bash
python3 manage.py migrate --fake-initial
```

### 6. Verify Django Setup

```bash
python3 manage.py check
```

Expected output: `System check identified no issues (0 silenced).`

### 7. Load Fuel Station Data

If you have the CSV files:

```bash
python3 manage.py load_fuel_prices \
  --csv fuel-prices-for-be-assessment.csv \
  --cities uscities.csv \
  --reload
```

Expected output:
```
Loaded 6626 fuel station rows
Filtered Canadian rows: 620
Dropped duplicate rows: 2091
Rows matched to city coordinates: 6200
Rows missing city coordinates: 426
Successfully loaded fuel stations
```

### 8. Create an Admin User (Optional)

```bash
python3 manage.py createsuperuser
```

### 9. Start Development Server

```bash
python3 manage.py runserver 0.0.0.0:8000
```

You should see:
```
Starting development server at http://127.0.0.1:8000/
Quit the server with CONTROL-C.
```

### 10. Access the Application

- **UI**: http://127.0.0.1:8000/
- **Admin**: http://127.0.0.1:8000/admin/
- **API Index**: http://127.0.0.1:8000/api/
- **Health Check**: http://127.0.0.1:8000/api/health/

## Testing the API

### Test Health Endpoint

```bash
curl http://127.0.0.1:8000/api/health/
```

Response:
```json
{
  "ok": true,
  "stations": 6626,
  "stations_with_coordinates": 6200,
  "stations_missing_coordinates": 426
}
```

### Test Route Optimization

```bash
curl -X POST http://127.0.0.1:8000/api/route/optimize/ \
  -H 'Content-Type: application/json' \
  -d '{
    "start": {"lat": 34.0522, "lng": -118.2437},
    "end": {"lat": 36.1699, "lng": -115.1398},
    "search_radius_miles": 40
  }'
```

## Project Files Overview

### New Django Files Created

```
/home/yash/Desktop/assignment/
├── manage.py                          # Django CLI
├── config/                            # Django project config
│   ├── __init__.py
│   ├── asgi.py                        # ASGI application
│   ├── settings.py                    # Django settings + app config
│   ├── urls.py                        # Main URL router
│   └── wsgi.py                        # WSGI application
├── fuel_api/                          # Django app
│   ├── __init__.py
│   ├── admin.py                       # Admin registration
│   ├── apps.py                        # App configuration
│   ├── models.py                      # FuelStation ORM model
│   ├── views.py                       # API views (health, optimize)
│   ├── serializers.py                 # DRF serializers
│   ├── urls.py                        # App-specific URL router
│   ├── tests.py                       # Django-discovered tests
│   ├── migrations/
│   │   └── 0001_initial.py            # Initial FuelStation migration
│   └── management/
│       └── commands/
│           └── load_fuel_prices.py    # Django management command for loading CSV
├── templates/
│   └── index.html                     # Django template (updated API endpoints)
├── fuel_optimizer/                    # Existing core logic (unchanged)
│   ├── optimizer.py
│   ├── routing.py
│   ├── geo.py
│   └── db.py
└── requirements.txt                   # Updated with Django dependencies
```

### Key Changes from Original

1. **HTTP Server**: Now uses Django + DRF instead of raw `http.server`
2. **Models**: Django ORM model for `FuelStation` maps to the SQLite table
3. **API Framework**: DRF provides request validation, serialization, and response formatting
4. **Configuration**: Django settings module includes admin, static files, WSGI, and ASGI
5. **Management**: Django management command for data loading replaces standalone scripts
6. **Templates**: Django templating system serves HTML UI
7. **Tests**: Django app tests run through `python3 manage.py test`

### Core Logic (Unchanged)

- `fuel_optimizer/optimizer.py` — Fuel stop selection algorithm
- `fuel_optimizer/routing.py` — OpenRouteService client + API budget
- `fuel_optimizer/geo.py` — Geographic calculations

## Troubleshooting

### Error: "ModuleNotFoundError: No module named 'django'"

**Solution**: Install dependencies with `pip install -r requirements.txt`

### Error: "Set ORS_API_KEY before calling OpenRouteService"

**Solution**: Export the API key: `export ORS_API_KEY="your-key"`.

Coordinate-to-coordinate route requests can run without this key using the OSRM
fallback. Text locations still require `ORS_API_KEY` for geocoding.

### Error: "No fuel station coordinates are available"

**Solution**: Run the data loader with city coordinates:

```bash
python3 manage.py load_fuel_prices --cities uscities.csv --reload
```

### Error: "table fuel_stations already exists" during migrate

**Solution**: The existing SQLite database already has the old table. Run:

```bash
python3 manage.py migrate --fake-initial
```

### Port 8000 Already in Use

**Solution**: Use a different port:

```bash
python3 manage.py runserver 0.0.0.0:8080
```

## Next Steps

1. **Run Tests**: `python3 manage.py test fuel_api`
2. **Deploy**: Use Gunicorn for production (see DJANGO_README.md)
3. **Customize**: Add authentication, logging, caching per your needs
4. **Extend**: Add new API endpoints or manage commands as needed

## Additional Resources

- [Django Documentation](https://docs.djangoproject.com/en/5.1/)
- [Django REST Framework](https://www.django-rest-framework.org/)
- [OpenRouteService API](https://openrouteservice.org/docs/)

---

For more details, see:
- `DJANGO_README.md` — Comprehensive Django app documentation
- `DOCUMENTATION.md` — Original feature documentation
