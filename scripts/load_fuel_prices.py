#!/usr/bin/env python3
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fuel_optimizer.db import (  # noqa: E402
    connect,
    count_missing_coordinates,
    count_stations,
    count_stations_with_coordinates,
    init_schema,
    replace_from_csv_with_stats,
)


def main() -> None:
    parser = argparse.ArgumentParser(description="Load local diesel prices into SQLite.")
    parser.add_argument("--csv", default="fuel-prices-for-be-assessment.csv")
    parser.add_argument("--cities", help="CSV of US city coordinates, such as uscities.csv")
    parser.add_argument("--db", default="fuel_stations.sqlite3")
    parser.add_argument("--reload", action="store_true")
    parser.add_argument(
        "--max-missing-coordinate-ratio",
        type=float,
        default=0.10,
        help="Exit non-zero if more than this fraction of loaded stations lacks coordinates.",
    )
    args = parser.parse_args()

    with connect(args.db) as connection:
        init_schema(connection)
        existing = count_stations(connection)
        if existing and not args.reload:
            print(f"Using existing {existing} fuel station rows from {args.db}")
            print(f"Stations with coordinates: {count_stations_with_coordinates(connection)}")
            print(f"Stations missing coordinates: {count_missing_coordinates(connection)}")
            return

        stats = replace_from_csv_with_stats(connection, args.csv, args.cities)
        print(f"Loaded {stats.loaded_rows} fuel station rows into {args.db}")
        print(f"Filtered Canadian rows: {stats.filtered_canadian_rows}")
        print(f"Dropped duplicate rows: {stats.duplicate_rows}")
        print(f"Rows matched to city coordinates: {stats.coordinate_matched_rows}")
        print(f"Rows missing city coordinates: {stats.coordinate_missing_rows}")

        if stats.unmatched_city_states:
            preview = ", ".join(
                f"{city}, {state}" for city, state in stats.unmatched_city_states[:20]
            )
            extra = len(stats.unmatched_city_states) - 20
            suffix = f" and {extra} more" if extra > 0 else ""
            print(f"Unmatched city/state pairs: {preview}{suffix}")

        missing_ratio = (
            stats.coordinate_missing_rows / stats.loaded_rows if stats.loaded_rows else 0.0
        )
        if missing_ratio > args.max_missing_coordinate_ratio:
            raise SystemExit(
                "Too many stations are missing coordinates "
                f"({stats.coordinate_missing_rows}/{stats.loaded_rows})."
            )


if __name__ == "__main__":
    main()
