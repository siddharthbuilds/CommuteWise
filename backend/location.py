from pathlib import Path
DATABASE_DIR = Path(__file__).resolve().parent / "database"

from geopy.exc import GeopyError
from geopy.extra.rate_limiter import RateLimiter
from geopy.geocoders import Nominatim
from geopy.point import Point
import json
import threading

with open(DATABASE_DIR / "all_coords.json", "r") as f:
    all_coords = json.load(f)

# Nominatim's usage policy requires an identifying user agent.
geolocator = Nominatim(user_agent="CommuteWise/1.0 (Chennai transit route planner)")

# Restrict free-text geocoding to the Chennai metropolitan area so that e.g.
# "Anna Nagar" cannot resolve to a place in another city.
CHENNAI_VIEWBOX = [Point(12.60, 79.80), Point(13.35, 80.45)]  # south-west, north-east

# Nominatim allows at most 1 request per second.
_geocode = RateLimiter(
    geolocator.geocode,
    min_delay_seconds=1.0,
    swallow_exceptions=False,
)

_geocode_cache = {}  # normalised query -> [lat, lon] or None
_geocode_lock = threading.Lock()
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

    return _geocode_place(place, query)


def _geocode_place(place, query):
    """Geocode free text within Chennai; successful and empty results are cached."""
    with _geocode_lock:
        if query in _geocode_cache:
            return _geocode_cache[query]

        try:
            location = _geocode(
                place,
                timeout=5,
                viewbox=CHENNAI_VIEWBOX,
                bounded=True,
                country_codes="in",
            )
        except GeopyError:
            # Temporary failure: do not cache, so the next request can retry.
            return None

        result = [location.latitude, location.longitude] if location else None
        _geocode_cache[query] = result
        return result
   
