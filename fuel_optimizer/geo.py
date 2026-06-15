from __future__ import annotations

from dataclasses import dataclass
from math import asin, cos, radians, sin, sqrt

EARTH_RADIUS_MILES = 3958.7613
METERS_PER_MILE = 1609.344


@dataclass(frozen=True)
class Coordinate:
    lat: float
    lng: float


@dataclass(frozen=True)
class RoutePoint:
    coordinate: Coordinate
    mile: float


def haversine_miles(a: Coordinate, b: Coordinate) -> float:
    lat1 = radians(a.lat)
    lat2 = radians(b.lat)
    dlat = radians(b.lat - a.lat)
    dlng = radians(b.lng - a.lng)

    h = sin(dlat / 2) ** 2 + cos(lat1) * cos(lat2) * sin(dlng / 2) ** 2
    return 2 * EARTH_RADIUS_MILES * asin(sqrt(h))


def route_points_with_mileage(polyline: list[Coordinate]) -> list[RoutePoint]:
    if not polyline:
        return []

    points = [RoutePoint(polyline[0], 0.0)]
    total = 0.0
    previous = polyline[0]
    for coordinate in polyline[1:]:
        total += haversine_miles(previous, coordinate)
        points.append(RoutePoint(coordinate, total))
        previous = coordinate
    return points


def interpolate_at_mile(route: list[RoutePoint], mile: float) -> Coordinate:
    if not route:
        raise ValueError("route must contain at least one point")
    if mile <= 0:
        return route[0].coordinate
    if mile >= route[-1].mile:
        return route[-1].coordinate

    previous = route[0]
    for current in route[1:]:
        if current.mile >= mile:
            segment_miles = current.mile - previous.mile
            if segment_miles <= 0:
                return current.coordinate
            ratio = (mile - previous.mile) / segment_miles
            return Coordinate(
                lat=previous.coordinate.lat
                + (current.coordinate.lat - previous.coordinate.lat) * ratio,
                lng=previous.coordinate.lng
                + (current.coordinate.lng - previous.coordinate.lng) * ratio,
            )
        previous = current

    return route[-1].coordinate

