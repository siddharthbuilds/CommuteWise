import logging
import time as time_module
from datetime import datetime, timedelta
from pathlib import Path

import joblib
import pandas as pd
import requests

logger = logging.getLogger(__name__)

model = joblib.load(Path(__file__).resolve().parent / "random_reg_model.pkl")

CHENNAI_LAT = 13.0827
CHENNAI_LON = 80.2707

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
# The forecast API serves recent past days; older dates need the archive API.
FORECAST_PAST_DAYS_LIMIT = 5

REQUEST_TIMEOUT_SECONDS = 5
CACHE_TTL_SECONDS = 3600

# Typical Chennai conditions, used when the weather service is unavailable
# (or the date is outside the range it can serve).
DEFAULT_WEATHER = {"temperature": 29.0, "precipitation": 0.0, "rain": 0.0}

_weather_cache = {}  # date string -> (fetched_at, {"temperature_2m": [...], ...})


def _fetch_day_weather(day):
    """Return hourly weather lists for one day, or None if unavailable."""
    cached = _weather_cache.get(day.isoformat())
    if cached and time_module.time() - cached[0] < CACHE_TTL_SECONDS:
        return cached[1]

    use_archive = day < datetime.now().date() - timedelta(days=FORECAST_PAST_DAYS_LIMIT)
    params = {
        "latitude": CHENNAI_LAT,
        "longitude": CHENNAI_LON,
        "hourly": "temperature_2m,precipitation,rain",
        "start_date": day.isoformat(),
        "end_date": day.isoformat(),
        "timezone": "Asia/Kolkata",
    }
    try:
        response = requests.get(
            ARCHIVE_URL if use_archive else FORECAST_URL,
            params=params,
            timeout=REQUEST_TIMEOUT_SECONDS,
        )
        response.raise_for_status()
        hourly = response.json()["hourly"]
    except (requests.RequestException, KeyError, ValueError) as exc:
        logger.warning("Weather lookup failed for %s: %s", day, exc)
        return None

    _weather_cache[day.isoformat()] = (time_module.time(), hourly)
    return hourly


def get_weather(dt):
    """Weather for the requested date and hour, falling back to defaults."""
    hourly = _fetch_day_weather(dt.date())
    if hourly:
        try:
            temp = hourly["temperature_2m"][dt.hour]
            precipitation = hourly["precipitation"][dt.hour]
            rain = hourly["rain"][dt.hour]
            if None not in (temp, precipitation, rain):
                return {"temperature": temp, "precipitation": precipitation, "rain": rain}
        except (KeyError, IndexError):
            pass
    return DEFAULT_WEATHER


def build_features(date, time):
    dt = datetime.strptime(f"{date} {time}", "%Y-%m-%d %H:%M")
    hour = dt.hour
    weekday = dt.strftime("%a")
    rushhour = int((7 <= hour <= 10) or (17 <= hour <= 20))
    morning = int(6 <= hour < 12)
    afternoon = int(12 <= hour < 17)
    evening = int(17 <= hour < 22)

    weather = get_weather(dt)

    features = [[
        rushhour,
        weather["temperature"],
        weather["precipitation"],
        weather["rain"],
        int(weekday == "Fri"),
        int(weekday == "Mon"),
        int(weekday == "Sat"),
        int(weekday == "Sun"),
        int(weekday == "Thu"),
        int(weekday == "Tue"),
        int(weekday == "Wed"),
        afternoon,
        evening,
        morning,
    ]]
    return features


def predict_delay(date, time):
    features = pd.DataFrame(
        build_features(date, time), columns=list(model.feature_names_in_)
    )
    prediction = model.predict(features)
    return float(prediction[0])


if __name__ == "__main__":
    print(predict_delay("2026-06-16", "08:00"))
