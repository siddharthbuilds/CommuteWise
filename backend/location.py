from pathlib import Path
DATABASE_DIR = Path(__file__).resolve().parent / "database"

from geopy.exc import GeopyError
from geopy.geocoders import Nominatim
import json

with open(DATABASE_DIR / "all_coords.json", "r") as f:
    all_coords = json.load(f)

# Initialize Nominatim API (user_agent is required)
geolocator = Nominatim(user_agent="my_location")
COORD_LOOKUP = {
    place.lower(): coords
    for place, coords in all_coords.items()
}

MIN_PARTIAL_MATCH_LENGTH = 3


def get_matching_node(place):
    query = place.strip().lower()
    if not query:
        return None

    # Exact match
    for node in all_coords:
        if node.lower() == query:
            return node

    # Partial match (too-short queries would match almost any stop)
    if len(query) < MIN_PARTIAL_MATCH_LENGTH:
        return None
    for node in all_coords:
        node_lower = node.lower()

        if query in node_lower or node_lower in query:
            return node

    return None


def locate(place):
    query = place.strip().lower()
    if not query:
        return None

    # Exact match
    if query in COORD_LOOKUP:
        return COORD_LOOKUP[query]

    # Partial match (too-short queries would match almost any stop)
    if len(query) >= MIN_PARTIAL_MATCH_LENGTH:
        for key, coords in COORD_LOOKUP.items():
            if query in key or key in query:
                return coords

    # Geocoder fallback
    try:
        location = geolocator.geocode(place, timeout=5)
    except GeopyError:
        return None

    if location:
        return [location.latitude, location.longitude]

    return None
   
