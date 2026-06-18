import os
import logging

from django.conf import settings
from django.db.models import Q
import requests
from rest_framework import status
from rest_framework.decorators import api_view
from rest_framework.reverse import reverse
from rest_framework.response import Response

from .models import FuelStation
from .serializers import (
    HealthSerializer,
    OptimizeRouteRequestSerializer,
)
from fuel_optimizer.geo import Coordinate
from fuel_optimizer.optimizer import optimize_fuel_stops
from fuel_optimizer.routing import ApiCallBudget, OpenRouteServiceClient, OsrmClient


logger = logging.getLogger(__name__)


@api_view(['GET'])
def api_root(request, format=None):
    """
    API entrypoint with links to the available endpoints.
    """
    return Response(
        {
            'health': reverse('fuel_api:health', request=request, format=format),
            'optimize_route': reverse(
                'fuel_api:optimize_route',
                request=request,
                format=format,
            ),
        }
    )


@api_view(['GET'])
def health(request):
    """
    Health check endpoint.
    Returns database status and station coordinate coverage.
    """
    total_stations = FuelStation.objects.count()
    stations_with_coordinates = FuelStation.objects.filter(
        lat__isnull=False,
        lng__isnull=False
    ).count()
    stations_missing_coordinates = FuelStation.objects.filter(
        Q(lat__isnull=True) | Q(lng__isnull=True)
    ).count()

    data = {
        'ok': True,
        'stations': total_stations,
        'stations_with_coordinates': stations_with_coordinates,
        'stations_missing_coordinates': stations_missing_coordinates,
    }
    serializer = HealthSerializer(data)
    return Response(serializer.data)


@api_view(['POST'])
def optimize_route(request):
    """
    Route optimization endpoint.
    Accepts start/end locations and fuel model parameters.
    Returns optimized fuel stops and cost estimates.
    """
    serializer = OptimizeRouteRequestSerializer(data=request.data)
    if not serializer.is_valid():
        return Response(
            {'errors': serializer.errors},
            status=status.HTTP_400_BAD_REQUEST
        )

    try:
        data = serializer.validated_data
        start = _parse_location(data['start'])
        end = _parse_location(data['end'])

        # Check if we have station data
        if FuelStation.objects.filter(lat__isnull=False, lng__isnull=False).count() == 0:
            return Response(
                {
                    'error': 'No fuel station coordinates are available. Run the loader '
                    'with a city coordinate file before optimizing real routes.'
                },
                status=status.HTTP_400_BAD_REQUEST
            )

        route = _route_between(start, end)

        # Define local station lookup function
        def lookup(coordinate: Coordinate, radius: float):
            return _cheapest_stations_near(coordinate, radius, limit=5)

        # Optimize fuel stops
        plan = optimize_fuel_stops(
            route.polyline,
            lookup,
            tank_range_miles=data.get('tank_range_miles', 500.0),
            reserve_miles=data.get('reserve_miles', 50.0),
            search_radius_miles=data.get('search_radius_miles', 30.0),
            miles_per_gallon=data.get('miles_per_gallon', 10.0),
        )

        # Serialize the plan
        result = {
            'route_miles': round(plan.route_miles, 2),
            'api_calls_used': route.api_calls_used,
            'total_fuel_cost': round(plan.total_fuel_cost, 2),
            'total_trip_gallons': round(plan.total_trip_gallons, 2),
            'assumptions': {
                'starts_with_full_tank': True,
                'tank_range_miles': plan.tank_range_miles,
                'search_radius_miles': plan.search_radius_miles,
            },
            'fuel_stops': [
                {
                    'route_mile': round(stop.route_mile, 2),
                    'detour_miles': round(stop.detour_miles, 2),
                    'gallons': round(stop.gallons, 2),
                    'cost': round(stop.cost, 2),
                    'station': {
                        'id': stop.station.id,
                        'opis_id': stop.station.opis_id,
                        'name': stop.station.name,
                        'address': stop.station.address,
                        'city': stop.station.city,
                        'state': stop.station.state,
                        'retail_price': stop.station.retail_price,
                        'lat': stop.station.lat,
                        'lng': stop.station.lng,
                    },
                }
                for stop in plan.stops
            ],
        }

        return Response(result)

    except (ValueError, LookupError, RuntimeError) as exc:
        return Response(
            {'error': str(exc)},
            status=status.HTTP_400_BAD_REQUEST
        )
    except requests.RequestException as exc:
        logger.exception('Route provider request failed')
        return Response(
            {'error': f'Route provider request failed: {exc}'},
            status=status.HTTP_502_BAD_GATEWAY
        )


def _parse_location(value):
    """
    Parse location from either a coordinate dict or string.
    """
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        try:
            return Coordinate(lat=float(value['lat']), lng=float(value['lng']))
        except KeyError as exc:
            raise ValueError('Location coordinates must include lat and lng') from exc
        except (TypeError, ValueError) as exc:
            raise ValueError('Location coordinates must be numeric') from exc
    raise ValueError(f"Invalid location format: {value}")


def _route_between(start, end):
    """
    Route with OpenRouteService when configured, otherwise use OSRM for coordinates.
    """
    budget = ApiCallBudget(max_calls=settings.FUEL_OPTIMIZER_API_CALL_BUDGET)
    ors_api_key = os.environ.get('ORS_API_KEY') or getattr(settings, 'ORS_API_KEY', None)
    if ors_api_key:
        ors = OpenRouteServiceClient(api_key=ors_api_key, budget=budget)
        return ors.route(start, end)

    if isinstance(start, Coordinate) and isinstance(end, Coordinate):
        osrm = OsrmClient(budget=budget)
        return osrm.route(start, end)

    raise RuntimeError(
        'Set ORS_API_KEY before routing text locations. Coordinate routes can run '
        'without it using OSRM.'
    )


def _cheapest_stations_near(coordinate: Coordinate, radius_miles: float, limit: int = 10):
    """
    Local database query for stations near a coordinate within a radius.
    Returns up to `limit` stations sorted by price, then distance.
    """
    from math import cos, radians
    from fuel_optimizer.geo import haversine_miles

    # Bounding box for initial filter
    lat_delta = radius_miles / 69.0
    miles_per_lng_degree = max(1.0, 69.0 * cos(radians(coordinate.lat)))
    lng_delta = radius_miles / miles_per_lng_degree

    # Get stations within bounding box
    stations_qs = FuelStation.objects.filter(
        lat__isnull=False,
        lng__isnull=False,
        lat__gte=coordinate.lat - lat_delta,
        lat__lte=coordinate.lat + lat_delta,
        lng__gte=coordinate.lng - lng_delta,
        lng__lte=coordinate.lng + lng_delta,
    ).order_by('retail_price')

    # Filter to actual radius and calculate distances
    nearby = []
    for station in stations_qs:
        station_coord = Coordinate(station.lat, station.lng)
        distance = haversine_miles(coordinate, station_coord)
        if distance <= radius_miles:
            # Add distance as a computed property
            from fuel_optimizer.db import FuelStation as CoreFuelStation
            core_station = CoreFuelStation(
                id=station.id,
                opis_id=station.opis_id,
                name=station.name,
                address=station.address,
                city=station.city,
                state=station.state,
                rack_id=station.rack_id,
                retail_price=station.retail_price,
                lat=station.lat,
                lng=station.lng,
                distance_miles=distance,
            )
            nearby.append(core_station)

    # Sort by price then distance
    nearby.sort(key=lambda s: (s.retail_price, s.distance_miles or 0.0))
    return nearby[:limit]
