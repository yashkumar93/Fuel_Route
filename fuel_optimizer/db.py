from __future__ import annotations

import csv
import sqlite3
from collections.abc import Iterable
from dataclasses import dataclass
from math import cos, radians
from pathlib import Path

from .geo import Coordinate, haversine_miles


@dataclass(frozen=True)
class FuelStation:
    id: int
    opis_id: str
    name: str
    address: str
    city: str
    state: str
    rack_id: str
    retail_price: float
    lat: float | None = None
    lng: float | None = None
    distance_miles: float | None = None


@dataclass(frozen=True)
class CsvLoadStats:
    loaded_rows: int
    filtered_canadian_rows: int
    duplicate_rows: int
    coordinate_matched_rows: int
    coordinate_missing_rows: int
    unmatched_city_states: tuple[tuple[str, str], ...]


CANADIAN_PROVINCE_CODES = frozenset(
    {"AB", "BC", "MB", "NB", "NL", "NS", "NT", "NU", "ON", "PE", "QC", "SK", "YT"}
)


def connect(db_path: str | Path) -> sqlite3.Connection:
    connection = sqlite3.connect(str(db_path))
    connection.row_factory = sqlite3.Row
    return connection


def init_schema(connection: sqlite3.Connection) -> None:
    connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS fuel_stations (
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

        CREATE INDEX IF NOT EXISTS idx_fuel_stations_coordinates
            ON fuel_stations (lat, lng);
        CREATE INDEX IF NOT EXISTS idx_fuel_stations_price
            ON fuel_stations (retail_price);
        """
    )
    connection.commit()


def load_csv(
    connection: sqlite3.Connection,
    csv_path: str | Path,
    cities_path: str | Path | None = None,
) -> int:
    return load_csv_with_stats(connection, csv_path, cities_path).loaded_rows


def load_csv_with_stats(
    connection: sqlite3.Connection,
    csv_path: str | Path,
    cities_path: str | Path | None = None,
) -> CsvLoadStats:
    init_schema(connection)
    city_coordinates = _load_city_coordinates(cities_path) if cities_path else {}
    seen_station_keys: set[tuple[str, str, str]] = set()
    filtered_canadian_rows = 0
    duplicate_rows = 0
    coordinate_matched_rows = 0
    unmatched_city_states: set[tuple[str, str]] = set()
    rows: list[tuple[object, ...]] = []

    with Path(csv_path).open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            state = row.get("State", "").strip().upper()
            if state in CANADIAN_PROVINCE_CODES:
                filtered_canadian_rows += 1
                continue

            key = (
                row.get("OPIS Truckstop ID", "").strip(),
                _normalize_lookup_text(row.get("City", "")),
                state,
            )
            if key in seen_station_keys:
                duplicate_rows += 1
                continue
            seen_station_keys.add(key)

            coordinate = city_coordinates.get((key[1], state))
            if coordinate is None:
                unmatched_city_states.add((row.get("City", "").strip(), state))
            else:
                coordinate_matched_rows += 1
            rows.append(_normalize_row(row, coordinate))

    connection.executemany(
        """
        INSERT INTO fuel_stations (
            opis_id, name, address, city, state, rack_id, retail_price, lat, lng
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        rows,
    )
    connection.commit()
    return CsvLoadStats(
        loaded_rows=len(rows),
        filtered_canadian_rows=filtered_canadian_rows,
        duplicate_rows=duplicate_rows,
        coordinate_matched_rows=coordinate_matched_rows,
        coordinate_missing_rows=len(rows) - coordinate_matched_rows,
        unmatched_city_states=tuple(sorted(unmatched_city_states)),
    )


def replace_from_csv(
    connection: sqlite3.Connection,
    csv_path: str | Path,
    cities_path: str | Path | None = None,
) -> int:
    return replace_from_csv_with_stats(connection, csv_path, cities_path).loaded_rows


def replace_from_csv_with_stats(
    connection: sqlite3.Connection,
    csv_path: str | Path,
    cities_path: str | Path | None = None,
) -> CsvLoadStats:
    init_schema(connection)
    connection.execute("DELETE FROM fuel_stations")
    connection.commit()
    return load_csv_with_stats(connection, csv_path, cities_path)


def count_stations(connection: sqlite3.Connection) -> int:
    return int(connection.execute("SELECT COUNT(*) FROM fuel_stations").fetchone()[0])


def count_missing_coordinates(connection: sqlite3.Connection) -> int:
    return int(
        connection.execute(
            "SELECT COUNT(*) FROM fuel_stations WHERE lat IS NULL OR lng IS NULL"
        ).fetchone()[0]
    )


def count_stations_with_coordinates(connection: sqlite3.Connection) -> int:
    return int(
        connection.execute(
            "SELECT COUNT(*) FROM fuel_stations WHERE lat IS NOT NULL AND lng IS NOT NULL"
        ).fetchone()[0]
    )


def stations_missing_coordinates(
    connection: sqlite3.Connection, limit: int | None = None
) -> Iterable[FuelStation]:
    sql = """
        SELECT * FROM fuel_stations
        WHERE lat IS NULL OR lng IS NULL
        ORDER BY id
    """
    params: tuple[object, ...] = ()
    if limit is not None:
        sql += " LIMIT ?"
        params = (limit,)
    for row in connection.execute(sql, params):
        yield _station_from_row(row)


def update_station_coordinates(
    connection: sqlite3.Connection, station_id: int, coordinate: Coordinate
) -> None:
    connection.execute(
        "UPDATE fuel_stations SET lat = ?, lng = ? WHERE id = ?",
        (coordinate.lat, coordinate.lng, station_id),
    )
    connection.commit()


def cheapest_stations_near(
    connection: sqlite3.Connection,
    coordinate: Coordinate,
    radius_miles: float,
    limit: int = 10,
) -> list[FuelStation]:
    lat_delta = radius_miles / 69.0
    miles_per_lng_degree = max(1.0, 69.0 * cos(radians(coordinate.lat)))
    lng_delta = radius_miles / miles_per_lng_degree
    rows = connection.execute(
        """
        SELECT * FROM fuel_stations
        WHERE lat BETWEEN ? AND ?
          AND lng BETWEEN ? AND ?
          AND lat IS NOT NULL
          AND lng IS NOT NULL
        ORDER BY retail_price ASC
        """,
        (
            coordinate.lat - lat_delta,
            coordinate.lat + lat_delta,
            coordinate.lng - lng_delta,
            coordinate.lng + lng_delta,
        ),
    ).fetchall()

    nearby: list[FuelStation] = []
    for row in rows:
        station = _station_from_row(row)
        if station.lat is None or station.lng is None:
            continue
        station_coordinate = Coordinate(station.lat, station.lng)
        distance = haversine_miles(coordinate, station_coordinate)
        if distance <= radius_miles:
            nearby.append(
                FuelStation(
                    **{
                        **station.__dict__,
                        "distance_miles": distance,
                    }
                )
            )

    nearby.sort(key=lambda station: (station.retail_price, station.distance_miles or 0.0))
    return nearby[:limit]


def _normalize_row(
    row: dict[str, str], coordinate: Coordinate | None = None
) -> tuple[object, ...]:
    lat = (
        coordinate.lat
        if coordinate is not None
        else _first_float(row, ("Latitude", "Lat", "lat", "latitude"))
    )
    lng = (
        coordinate.lng
        if coordinate is not None
        else _first_float(row, ("Longitude", "Lng", "Lon", "lng", "longitude", "lon"))
    )
    return (
        row.get("OPIS Truckstop ID", "").strip(),
        row.get("Truckstop Name", "").strip(),
        row.get("Address", "").strip(),
        row.get("City", "").strip(),
        row.get("State", "").strip().upper(),
        row.get("Rack ID", "").strip(),
        float(row.get("Retail Price", "0") or 0),
        lat,
        lng,
    )


def _load_city_coordinates(cities_path: str | Path) -> dict[tuple[str, str], Coordinate]:
    coordinates: dict[tuple[str, str], Coordinate] = {}
    with Path(cities_path).open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        for row in reader:
            city = row.get("city") or row.get("City") or row.get("city_ascii") or ""
            state = row.get("state_id") or row.get("State") or row.get("state") or ""
            lat = _first_float(row, ("lat", "Lat", "latitude", "Latitude"))
            lng = _first_float(row, ("lng", "Lng", "lon", "Lon", "longitude", "Longitude"))
            if not city or not state or lat is None or lng is None:
                continue
            key = (_normalize_lookup_text(city), state.strip().upper())
            coordinates.setdefault(key, Coordinate(lat=lat, lng=lng))
    return coordinates


def _normalize_lookup_text(value: str) -> str:
    return " ".join(value.strip().casefold().split())


def _first_float(row: dict[str, str], keys: tuple[str, ...]) -> float | None:
    for key in keys:
        value = row.get(key)
        if value not in (None, ""):
            return float(value)
    return None


def _station_from_row(row: sqlite3.Row) -> FuelStation:
    return FuelStation(
        id=int(row["id"]),
        opis_id=str(row["opis_id"]),
        name=str(row["name"]),
        address=str(row["address"]),
        city=str(row["city"]),
        state=str(row["state"]),
        rack_id=str(row["rack_id"]),
        retail_price=float(row["retail_price"]),
        lat=None if row["lat"] is None else float(row["lat"]),
        lng=None if row["lng"] is None else float(row["lng"]),
    )
