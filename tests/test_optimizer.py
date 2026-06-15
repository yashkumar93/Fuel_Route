from __future__ import annotations

import unittest

from fuel_optimizer.db import FuelStation
from fuel_optimizer.geo import Coordinate
from fuel_optimizer.optimizer import optimize_fuel_stops


def station(id_: int, lat: float, lng: float, price: float) -> FuelStation:
    return FuelStation(
        id=id_,
        opis_id=str(id_),
        name=f"Station {id_}",
        address="",
        city="",
        state="",
        rack_id="",
        retail_price=price,
        lat=lat,
        lng=lng,
        distance_miles=0.0,
    )


class OptimizerTests(unittest.TestCase):
    def test_short_route_needs_no_fuel_stop(self) -> None:
        route = [Coordinate(0, 0), Coordinate(1, 0)]

        plan = optimize_fuel_stops(route, lambda _coord, _radius: [])

        self.assertEqual(plan.stops, [])
        self.assertGreater(plan.route_miles, 60)

    def test_selects_cheapest_station_near_usable_range(self) -> None:
        route = [Coordinate(0, 0), Coordinate(8, 0)]
        cheap = station(1, 6.52, 0.0, 3.0)
        expensive = station(2, 6.52, 0.0, 5.0)

        def lookup(_coordinate: Coordinate, _radius: float):
            return [cheap, expensive]

        plan = optimize_fuel_stops(route, lookup, miles_per_gallon=10)

        self.assertEqual(len(plan.stops), 1)
        self.assertEqual(plan.stops[0].station.id, cheap.id)
        self.assertGreater(plan.stops[0].gallons, 0)
        self.assertAlmostEqual(
            plan.total_fuel_cost,
            plan.stops[0].gallons * cheap.retail_price,
            places=6,
        )

    def test_raises_when_no_local_station_has_coordinates_near_target(self) -> None:
        route = [Coordinate(0, 0), Coordinate(8, 0)]

        with self.assertRaises(LookupError):
            optimize_fuel_stops(route, lambda _coord, _radius: [])


if __name__ == "__main__":
    unittest.main()

