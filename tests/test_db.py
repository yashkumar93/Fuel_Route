from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from fuel_optimizer.db import (
    cheapest_stations_near,
    connect,
    count_missing_coordinates,
    count_stations,
    count_stations_with_coordinates,
    replace_from_csv,
    replace_from_csv_with_stats,
)
from fuel_optimizer.geo import Coordinate


class DbTests(unittest.TestCase):
    def test_loads_provided_csv_without_coordinates(self) -> None:
        csv_path = Path("fuel-prices-for-be-assessment.csv")
        with tempfile.TemporaryDirectory() as tmpdir:
            with connect(Path(tmpdir) / "fuel.sqlite3") as connection:
                loaded = replace_from_csv(connection, csv_path)

                self.assertEqual(loaded, 6626)
                self.assertEqual(count_stations(connection), 6626)
                self.assertEqual(count_missing_coordinates(connection), 6626)

    def test_loads_city_centroid_coordinates_and_cleans_csv(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            csv_path = Path(tmpdir) / "fuel.csv"
            cities_path = Path(tmpdir) / "cities.csv"
            db_path = Path(tmpdir) / "fuel.sqlite3"
            csv_path.write_text(
                "\n".join(
                    [
                        "OPIS Truckstop ID,Truckstop Name,Address,City,State,Rack ID,Retail Price",
                        "1,Station A,Exit 1,Chicago,IL,10,3.10",
                        "1,Station A Duplicate,Exit 1,Chicago,IL,10,3.10",
                        "2,Canadian Station,Exit 2,Toronto,ON,20,3.50",
                        "3,Station B,Exit 3,Springfield,IL,30,3.20",
                    ]
                ),
                encoding="utf-8",
            )
            cities_path.write_text(
                "\n".join(
                    [
                        "city,state_id,lat,lng",
                        "Chicago,IL,41.8781,-87.6298",
                        "Springfield,IL,39.7817,-89.6501",
                    ]
                ),
                encoding="utf-8",
            )

            with connect(db_path) as connection:
                stats = replace_from_csv_with_stats(connection, csv_path, cities_path)

                self.assertEqual(stats.loaded_rows, 2)
                self.assertEqual(stats.filtered_canadian_rows, 1)
                self.assertEqual(stats.duplicate_rows, 1)
                self.assertEqual(stats.coordinate_matched_rows, 2)
                self.assertEqual(count_stations_with_coordinates(connection), 2)

    def test_cheapest_stations_near_uses_local_database_only(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            with connect(Path(tmpdir) / "fuel.sqlite3") as connection:
                connection.executescript(
                    """
                    CREATE TABLE fuel_stations (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        opis_id TEXT NOT NULL,
                        name TEXT NOT NULL,
                        address TEXT NOT NULL,
                        city TEXT NOT NULL,
                        state TEXT NOT NULL,
                        rack_id TEXT NOT NULL,
                        retail_price REAL NOT NULL,
                        lat REAL,
                        lng REAL
                    );
                    INSERT INTO fuel_stations
                    (opis_id, name, address, city, state, rack_id, retail_price, lat, lng)
                    VALUES
                    ('1', 'Expensive', '', '', 'CA', '', 5.00, 34.0, -118.0),
                    ('2', 'Cheap', '', '', 'CA', '', 3.00, 34.01, -118.0);
                    """
                )

                stations = cheapest_stations_near(
                    connection, Coordinate(34.0, -118.0), radius_miles=30
                )

        self.assertEqual([station.name for station in stations], ["Cheap", "Expensive"])


if __name__ == "__main__":
    unittest.main()
