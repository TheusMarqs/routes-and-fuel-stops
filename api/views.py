from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from .serializers import (
    RouteRequestSerializer,
    RouteResponseSerializer
)
from .utils import (
    load_fuel_prices,
    get_route,
    validate_us_coordinates,
    select_optimal_stops,
    calculate_total_cost
)


class RouteAPIView(APIView):
    def post(self, request):
        serializer = RouteRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        start = serializer.validated_data["start"]
        finish = serializer.validated_data["finish"]

        if not validate_us_coordinates(start) or not validate_us_coordinates(finish):
            return Response(
                {"error": "Start and finish must be within USA"},
                status=status.HTTP_400_BAD_REQUEST
            )

        try:
            route = get_route(start, finish)
        except Exception:
            return Response(
                {"error": "Failed to fetch route"},
                status=status.HTTP_400_BAD_REQUEST
            )

        fuel_df = load_fuel_prices()

        distance = route["distance_miles"]

        stops = select_optimal_stops(
            distance,
            route["decoded_coords"],
            fuel_df
        )

        total_cost, detailed_stops = calculate_total_cost(distance, stops)

        response_data = {
            "total_distance_miles": round(distance, 2),
            "fuel_stops_needed": len(detailed_stops),
            "fuel_stops": detailed_stops,
            "total_fuel_cost_usd": total_cost,
            "route_geometry": route["geometry"]
        }

        response_serializer = RouteResponseSerializer(response_data)

        return Response(response_serializer.data)
