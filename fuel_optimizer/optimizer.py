from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from .db import FuelStation
from .geo import Coordinate, RoutePoint, interpolate_at_mile, route_points_with_mileage

StationLookup = Callable[[Coordinate, float], list[FuelStation]]


@dataclass(frozen=True)
class FuelStop:
    station: FuelStation
    route_mile: float
    detour_miles: float
    gallons: float
    cost: float


@dataclass(frozen=True)
class FuelPlan:
    route_miles: float
    stops: list[FuelStop]
    total_fuel_cost: float
    total_trip_gallons: float
    tank_range_miles: float
    search_radius_miles: float


def optimize_fuel_stops(
    polyline: list[Coordinate],
    station_lookup: StationLookup,
    *,
    tank_range_miles: float = 500.0,
    reserve_miles: float = 50.0,
    search_radius_miles: float = 30.0,
    miles_per_gallon: float = 10.0,
) -> FuelPlan:
    if tank_range_miles <= reserve_miles:
        raise ValueError("tank_range_miles must be greater than reserve_miles")
    if miles_per_gallon <= 0:
        raise ValueError("miles_per_gallon must be positive")

    route = route_points_with_mileage(polyline)
    if not route:
        raise ValueError("polyline must contain at least one coordinate")

    total_miles = route[-1].mile
    usable_range = tank_range_miles - reserve_miles
    stop_miles = _choose_stop_miles(route, station_lookup, usable_range, search_radius_miles)

    stops: list[FuelStop] = []
    purchase_miles = stop_miles[1:] + [total_miles] if stop_miles else []
    for station_mile, next_mile in zip(stop_miles, purchase_miles, strict=True):
        station = _station_for_mile(
            route, station_lookup, station_mile, search_radius_miles
        )
        gallons = max(0.0, next_mile - station_mile) / miles_per_gallon
        stops.append(
            FuelStop(
                station=station,
                route_mile=station_mile,
                detour_miles=station.distance_miles or 0.0,
                gallons=gallons,
                cost=gallons * station.retail_price,
            )
        )

    return FuelPlan(
        route_miles=total_miles,
        stops=stops,
        total_fuel_cost=sum(stop.cost for stop in stops),
        total_trip_gallons=total_miles / miles_per_gallon,
        tank_range_miles=tank_range_miles,
        search_radius_miles=search_radius_miles,
    )


def _choose_stop_miles(
    route: list[RoutePoint],
    station_lookup: StationLookup,
    usable_range: float,
    search_radius_miles: float,
) -> list[float]:
    total_miles = route[-1].mile
    stop_miles: list[float] = []
    current_mile = 0.0

    while current_mile + usable_range < total_miles:
        target_mile = current_mile + usable_range
        chosen_mile = _nearest_mile_with_station(
            route, station_lookup, target_mile, current_mile, search_radius_miles
        )
        stop_miles.append(chosen_mile)
        current_mile = chosen_mile

    return stop_miles


def _nearest_mile_with_station(
    route: list[RoutePoint],
    station_lookup: StationLookup,
    target_mile: float,
    previous_stop_mile: float,
    search_radius_miles: float,
) -> float:
    probe_miles = [target_mile]
    probe_miles.extend(target_mile - step for step in range(25, 201, 25))
    probe_miles.extend(target_mile + step for step in range(25, 51, 25))

    lower_bound = previous_stop_mile + 100.0
    upper_bound = min(route[-1].mile, target_mile + 50.0)
    for mile in probe_miles:
        if mile < lower_bound or mile > upper_bound:
            continue
        coordinate = interpolate_at_mile(route, mile)
        if station_lookup(coordinate, search_radius_miles):
            return mile

    raise LookupError(
        "No fuel station with coordinates was found within the search radius near "
        f"mile {target_mile:.1f}. Load/geocode station coordinates or increase the "
        "search radius."
    )


def _station_for_mile(
    route: list[RoutePoint],
    station_lookup: StationLookup,
    mile: float,
    search_radius_miles: float,
) -> FuelStation:
    coordinate = interpolate_at_mile(route, mile)
    stations = station_lookup(coordinate, search_radius_miles)
    if not stations:
        raise LookupError(f"No fuel station found near mile {mile:.1f}")
    return stations[0]
