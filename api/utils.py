import os
import math
import requests
import pandas as pd
import polyline
from django.conf import settings

ORS_API_KEY = os.getenv("ORS_API_KEY")

MAX_RANGE_MILES = 500
MPG = 10
TANK_CAPACITY_GALLONS = MAX_RANGE_MILES / MPG

FUEL_DF = None


US_STATE_ABBR = {
    "Alabama": "AL", "Alaska": "AK", "Arizona": "AZ", "Arkansas": "AR",
    "California": "CA", "Colorado": "CO", "Connecticut": "CT",
    "Delaware": "DE", "Florida": "FL", "Georgia": "GA",
    "Hawaii": "HI", "Idaho": "ID", "Illinois": "IL",
    "Indiana": "IN", "Iowa": "IA", "Kansas": "KS",
    "Kentucky": "KY", "Louisiana": "LA", "Maine": "ME",
    "Maryland": "MD", "Massachusetts": "MA", "Michigan": "MI",
    "Minnesota": "MN", "Mississippi": "MS", "Missouri": "MO",
    "Montana": "MT", "Nebraska": "NE", "Nevada": "NV",
    "New Hampshire": "NH", "New Jersey": "NJ",
    "New Mexico": "NM", "New York": "NY",
    "North Carolina": "NC", "North Dakota": "ND",
    "Ohio": "OH", "Oklahoma": "OK", "Oregon": "OR",
    "Pennsylvania": "PA", "Rhode Island": "RI",
    "South Carolina": "SC", "South Dakota": "SD",
    "Tennessee": "TN", "Texas": "TX", "Utah": "UT",
    "Vermont": "VT", "Virginia": "VA", "Washington": "WA",
    "West Virginia": "WV", "Wisconsin": "WI", "Wyoming": "WY"
}


def load_fuel_prices():
    global FUEL_DF

    if FUEL_DF is not None:
        return FUEL_DF

    csv_path = os.path.join(settings.BASE_DIR, "fuel-prices-for-be-assessment.csv")
    df = pd.read_csv(csv_path)

    df = df.rename(columns={
        "OPIS Truckstop ID": "station_id",
        "Truckstop Name": "station_name",
        "Address": "address",
        "City": "city",
        "State": "state",
        "Retail Price": "price"
    })

    df["price"] = df["price"].astype(float)

    FUEL_DF = df
    return df


def validate_us_coordinates(coords):
    lng, lat = coords
    return -125 <= lng <= -66 and 24 <= lat <= 49


def get_route(start_coords, finish_coords):
    url = "https://api.openrouteservice.org/v2/directions/driving-car"

    response = requests.post(
        url,
        headers={
            "Authorization": ORS_API_KEY,
            "Content-Type": "application/json"
        },
        json={"coordinates": [start_coords, finish_coords]}
    )

    response.raise_for_status()
    data = response.json()

    route = data["routes"][0]
    distance_miles = route["summary"]["distance"] * 0.000621371
    geometry = route["geometry"]

    decoded_coords = polyline.decode(geometry)

    return {
        "distance_miles": distance_miles,
        "geometry": geometry,
        "decoded_coords": decoded_coords
    }


def haversine(lat1, lon1, lat2, lon2):
    R = 3958.8
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)

    a = math.sin(dphi/2)**2 + math.cos(phi1)*math.cos(phi2)*math.sin(dlambda/2)**2
    return 2 * R * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def get_point_at_distance(route_coords, target_miles):
    accumulated = 0

    for i in range(1, len(route_coords)):
        lat1, lon1 = route_coords[i - 1]
        lat2, lon2 = route_coords[i]

        segment = haversine(lat1, lon1, lat2, lon2)
        accumulated += segment

        if accumulated >= target_miles:
            return lat2, lon2

    return route_coords[-1]

def get_state_from_coords(lat, lon):
    try:
        response = requests.get(
            "https://nominatim.openstreetmap.org/reverse",
            params={"lat": lat, "lon": lon, "format": "json"},
            headers={"User-Agent": "django-assessment-app"},
            timeout=5
        )

        if response.status_code != 200:
            return None

        data = response.json()
        state_name = data.get("address", {}).get("state")

        if state_name and state_name in US_STATE_ABBR:
            return US_STATE_ABBR[state_name]

    except Exception:
        pass

    return None


def select_optimal_stops(distance, route_coords, fuel_df):
    stops_needed = max(0, math.ceil(distance / MAX_RANGE_MILES) - 1)

    stops = []

    for i in range(1, stops_needed + 1):
        target_miles = i * MAX_RANGE_MILES
        lat, lon = get_point_at_distance(route_coords, target_miles)

        state_abbr = get_state_from_coords(lat, lon)

        if not state_abbr:
            for offset in [10, -10, 20, -20]:
                lat_alt, lon_alt = get_point_at_distance(route_coords, target_miles + offset)
                state_abbr = get_state_from_coords(lat_alt, lon_alt)
                if state_abbr:
                    break

        if not state_abbr:
            continue

        candidates = fuel_df[fuel_df["state"] == state_abbr]

        if candidates.empty:
            continue

        cheapest = candidates.sort_values("price").iloc[0]
        stops.append(cheapest.to_dict())

    return stops


def calculate_total_cost(distance, stops):
    total_fuel_needed = distance / MPG
    
    fuel_from_start = TANK_CAPACITY_GALLONS
    
    fuel_to_buy = max(0, total_fuel_needed - fuel_from_start)
    
    if not stops:
        return 0.00, []
    
    total_cost = 0
    detailed_stops = []
    remaining_fuel_to_buy = fuel_to_buy
    
    for i, stop in enumerate(stops):
        if i < len(stops) - 1:
            gallons_to_fill = TANK_CAPACITY_GALLONS
        else:
            gallons_to_fill = min(TANK_CAPACITY_GALLONS, remaining_fuel_to_buy)
        
        cost = gallons_to_fill * stop["price"]
        total_cost += cost
        remaining_fuel_to_buy -= gallons_to_fill
        
        detailed_stops.append({
            "station_id": int(stop["station_id"]),
            "station_name": stop["station_name"],
            "address": stop["address"],
            "city": stop["city"],
            "state": stop["state"],
            "price": round(stop["price"], 3),
            "gallons_filled": round(gallons_to_fill, 2),
            "cost": round(cost, 2),
        })

    return round(total_cost, 2), detailed_stops