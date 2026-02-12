from rest_framework import serializers


class RouteRequestSerializer(serializers.Serializer):
    start = serializers.ListField(
        child=serializers.FloatField(),
        min_length=2,
        max_length=2
    )
    finish = serializers.ListField(
        child=serializers.FloatField(),
        min_length=2,
        max_length=2
    )


class FuelStopSerializer(serializers.Serializer):
    station_id = serializers.IntegerField()
    station_name = serializers.CharField()
    address = serializers.CharField()
    city = serializers.CharField()
    state = serializers.CharField()
    price = serializers.FloatField()
    gallons_filled = serializers.FloatField()
    cost = serializers.FloatField()


class RouteResponseSerializer(serializers.Serializer):
    total_distance_miles = serializers.FloatField()
    fuel_stops_needed = serializers.IntegerField()
    fuel_stops = FuelStopSerializer(many=True)
    total_fuel_cost_usd = serializers.FloatField()
    route_geometry = serializers.CharField()
