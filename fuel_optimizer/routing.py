from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any
from pathlib import Path

import requests

from .geo import Coordinate, METERS_PER_MILE


def _load_env_file() -> None:
    env_path = Path.cwd() / ".env"
    if not env_path.exists():
        return

    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


_load_env_file()

ORS_BASE_URL = "https://api.openrouteservice.org"
OSRM_BASE_URL = "https://router.project-osrm.org"


@dataclass(frozen=True)
class Route:
    polyline: list[Coordinate]
    distance_miles: float
    api_calls_used: int


class ApiCallBudget:
    def __init__(self, max_calls: int = 3) -> None:
        self.max_calls = max_calls
        self.calls_used = 0

    def request(self, method: str, url: str, **kwargs: Any) -> requests.Response:
        if self.calls_used >= self.max_calls:
            raise RuntimeError(f"External API call budget exceeded ({self.max_calls})")
        self.calls_used += 1
        response = requests.request(method, url, **kwargs)
        response.raise_for_status()
        return response


class OpenRouteServiceClient:
    def __init__(
        self,
        api_key: str | None = None,
        *,
        profile: str = "driving-hgv",
        timeout_seconds: float = 20.0,
        budget: ApiCallBudget | None = None,
    ) -> None:
        self.api_key = api_key or os.environ.get("ORS_API_KEY")
        if not self.api_key:
            raise RuntimeError("Set ORS_API_KEY before calling OpenRouteService")
        self.profile = profile
        self.timeout_seconds = timeout_seconds
        self.budget = budget or ApiCallBudget(max_calls=3)

    def route(self, start: Coordinate | str, end: Coordinate | str) -> Route:
        start_coordinate = self._coerce_coordinate(start)
        end_coordinate = self._coerce_coordinate(end)
        url = f"{ORS_BASE_URL}/v2/directions/{self.profile}/geojson"
        payload = {
            "coordinates": [
                [start_coordinate.lng, start_coordinate.lat],
                [end_coordinate.lng, end_coordinate.lat],
            ],
            "instructions": False,
        }
        response = self.budget.request(
            "POST",
            url,
            headers={"Authorization": self.api_key, "Content-Type": "application/json"},
            json=payload,
            timeout=self.timeout_seconds,
        )
        data = response.json()
        feature = data["features"][0]
        coordinates = [
            Coordinate(lat=lat, lng=lng)
            for lng, lat in feature["geometry"]["coordinates"]
        ]
        distance_meters = feature["properties"]["summary"]["distance"]
        return Route(
            polyline=coordinates,
            distance_miles=distance_meters / METERS_PER_MILE,
            api_calls_used=self.budget.calls_used,
        )

    def geocode(self, location: str) -> Coordinate:
        response = self.budget.request(
            "GET",
            f"{ORS_BASE_URL}/geocode/search",
            params={"api_key": self.api_key, "text": location, "size": 1},
            timeout=self.timeout_seconds,
        )
        data = response.json()
        features = data.get("features") or []
        if not features:
            raise LookupError(f"OpenRouteService could not geocode: {location}")
        lng, lat = features[0]["geometry"]["coordinates"]
        return Coordinate(lat=lat, lng=lng)

    def _coerce_coordinate(self, value: Coordinate | str) -> Coordinate:
        if isinstance(value, Coordinate):
            return value
        return self.geocode(value)


class OsrmClient:
    def __init__(
        self,
        *,
        timeout_seconds: float = 20.0,
        budget: ApiCallBudget | None = None,
    ) -> None:
        self.timeout_seconds = timeout_seconds
        self.budget = budget or ApiCallBudget(max_calls=3)

    def route(self, start: Coordinate, end: Coordinate) -> Route:
        coordinates = f"{start.lng},{start.lat};{end.lng},{end.lat}"
        response = self.budget.request(
            "GET",
            f"{OSRM_BASE_URL}/route/v1/driving/{coordinates}",
            params={"overview": "full", "geometries": "geojson"},
            timeout=self.timeout_seconds,
        )
        data = response.json()
        if data.get("code") != "Ok":
            raise LookupError(f"OSRM routing failed: {data.get('message', data)}")
        route = data["routes"][0]
        polyline = [
            Coordinate(lat=lat, lng=lng)
            for lng, lat in route["geometry"]["coordinates"]
        ]
        return Route(
            polyline=polyline,
            distance_miles=route["distance"] / METERS_PER_MILE,
            api_calls_used=self.budget.calls_used,
        )

