from __future__ import annotations

import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from .db import (
    cheapest_stations_near,
    connect,
    count_missing_coordinates,
    count_stations,
    count_stations_with_coordinates,
)
from .geo import Coordinate
from .optimizer import optimize_fuel_stops
from .routing import ApiCallBudget, OpenRouteServiceClient

DEFAULT_DB_PATH = Path("fuel_stations.sqlite3")
ROOT_DIR = Path(__file__).resolve().parents[1]
FRONTEND_DIR = ROOT_DIR / "frontend"


class FuelOptimizerHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path in ("/", "/index.html"):
            self._send_file(FRONTEND_DIR / "index.html", "text/html; charset=utf-8")
            return
        if path == "/favicon.ico":
            self.send_response(204)
            self.end_headers()
            return
        if path != "/health":
            self._send_json({"error": "not found"}, status=404)
            return
        db_path = Path(os.environ.get("FUEL_DB_PATH", DEFAULT_DB_PATH))
        if db_path.exists():
            with connect(db_path) as connection:
                payload = {
                    "ok": True,
                    "stations": count_stations(connection),
                    "stations_with_coordinates": count_stations_with_coordinates(connection),
                    "stations_missing_coordinates": count_missing_coordinates(connection),
                }
        else:
            payload = {"ok": True, "stations": 0, "stations_missing_coordinates": 0}
        self._send_json(payload)

    def do_POST(self) -> None:
        if urlparse(self.path).path != "/route/optimize":
            self._send_json({"error": "not found"}, status=404)
            return

        try:
            request = self._read_json()
            start = _parse_location(request["start"])
            end = _parse_location(request["end"])
            db_path = Path(request.get("db_path") or os.environ.get("FUEL_DB_PATH", DEFAULT_DB_PATH))

            budget = ApiCallBudget(max_calls=3)
            ors = OpenRouteServiceClient(budget=budget)
            route = ors.route(start, end)

            with connect(db_path) as connection:
                if count_stations_with_coordinates(connection) == 0:
                    raise ValueError(
                        "No fuel station coordinates are available. Run the loader "
                        "with a city coordinate file before optimizing real routes."
                    )

                def lookup(coordinate: Coordinate, radius: float):
                    return cheapest_stations_near(connection, coordinate, radius, limit=5)

                plan = optimize_fuel_stops(
                    route.polyline,
                    lookup,
                    tank_range_miles=float(request.get("tank_range_miles", 500.0)),
                    reserve_miles=float(request.get("reserve_miles", 50.0)),
                    search_radius_miles=float(request.get("search_radius_miles", 30.0)),
                    miles_per_gallon=float(request.get("miles_per_gallon", 10.0)),
                )

            self._send_json(_serialize_plan(plan, route.api_calls_used))
        except Exception as exc:
            self._send_json({"error": str(exc)}, status=400)

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length)
        return json.loads(body.decode("utf-8"))

    def _send_json(self, payload: dict, status: int = 200) -> None:
        body = json.dumps(payload, indent=2).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_file(self, path: Path, content_type: str) -> None:
        if not path.exists():
            self._send_json({"error": "frontend not found"}, status=404)
            return
        body = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def run() -> None:
    port = int(os.environ.get("PORT", "8000"))
    server = ThreadingHTTPServer(("127.0.0.1", port), FuelOptimizerHandler)
    print(f"Fuel optimizer listening on http://127.0.0.1:{port}")
    server.serve_forever()


def _parse_location(value) -> Coordinate | str:
    if isinstance(value, str):
        return value
    return Coordinate(lat=float(value["lat"]), lng=float(value["lng"]))


def _serialize_plan(plan, api_calls_used: int) -> dict:
    return {
        "route_miles": round(plan.route_miles, 2),
        "api_calls_used": api_calls_used,
        "total_fuel_cost": round(plan.total_fuel_cost, 2),
        "total_trip_gallons": round(plan.total_trip_gallons, 2),
        "assumptions": {
            "starts_with_full_tank": True,
            "tank_range_miles": plan.tank_range_miles,
            "search_radius_miles": plan.search_radius_miles,
        },
        "fuel_stops": [
            {
                "route_mile": round(stop.route_mile, 2),
                "detour_miles": round(stop.detour_miles, 2),
                "gallons": round(stop.gallons, 2),
                "cost": round(stop.cost, 2),
                "station": {
                    "id": stop.station.id,
                    "opis_id": stop.station.opis_id,
                    "name": stop.station.name,
                    "address": stop.station.address,
                    "city": stop.station.city,
                    "state": stop.station.state,
                    "retail_price": stop.station.retail_price,
                    "lat": stop.station.lat,
                    "lng": stop.station.lng,
                },
            }
            for stop in plan.stops
        ],
    }


if __name__ == "__main__":
    run()
