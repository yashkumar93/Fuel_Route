from rest_framework import serializers
from .models import FuelStation


class FuelStationSerializer(serializers.ModelSerializer):
    class Meta:
        model = FuelStation
        fields = ['id', 'opis_id', 'name', 'address', 'city', 'state', 'retail_price', 'lat', 'lng']


class FuelStopSerializer(serializers.Serializer):
    """Serializer for a fuel stop recommendation."""
    route_mile = serializers.FloatField()
    detour_miles = serializers.FloatField()
    gallons = serializers.FloatField()
    cost = serializers.FloatField()
    station = FuelStationSerializer()


class FuelPlanSerializer(serializers.Serializer):
    """Serializer for the complete fuel optimization plan."""
    route_miles = serializers.FloatField()
    api_calls_used = serializers.IntegerField()
    total_fuel_cost = serializers.FloatField()
    total_trip_gallons = serializers.FloatField()
    assumptions = serializers.DictField()
    fuel_stops = FuelStopSerializer(many=True)


class HealthSerializer(serializers.Serializer):
    """Serializer for health check response."""
    ok = serializers.BooleanField()
    stations = serializers.IntegerField()
    stations_with_coordinates = serializers.IntegerField()
    stations_missing_coordinates = serializers.IntegerField()


class OptimizeRouteRequestSerializer(serializers.Serializer):
    """Serializer for route optimization request."""
    start = serializers.JSONField()  # {"lat": float, "lng": float} or string
    end = serializers.JSONField()    # {"lat": float, "lng": float} or string
    tank_range_miles = serializers.FloatField(required=False, default=500.0)
    reserve_miles = serializers.FloatField(required=False, default=50.0)
    search_radius_miles = serializers.FloatField(required=False, default=30.0)
    miles_per_gallon = serializers.FloatField(required=False, default=10.0)
    db_path = serializers.CharField(required=False)
