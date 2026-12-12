import pytest
import requests
from datetime import datetime

from routes import delay_model


@pytest.fixture(autouse=True)
def clear_cache():
    delay_model._weather_cache.clear()
    yield
    delay_model._weather_cache.clear()


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def raise_for_status(self):
        pass

    def json(self):
        return self.payload


def hourly_payload(temp_by_hour=29.0):
    return {
        "hourly": {
            "temperature_2m": [temp_by_hour + h for h in range(24)],
            "precipitation": [0.0] * 23 + [2.5],
            "rain": [0.0] * 23 + [2.0],
        }
    }


def test_uses_weather_for_requested_hour(monkeypatch):
    monkeypatch.setattr(requests, "get", lambda *a, **k: FakeResponse(hourly_payload(20)))
    weather = delay_model.get_weather(datetime(2026, 1, 1, 23, 0))
    assert weather == {"temperature": 43, "precipitation": 2.5, "rain": 2.0}


def test_falls_back_to_defaults_on_network_error(monkeypatch):
    def boom(*args, **kwargs):
        raise requests.ConnectionError("offline")

    monkeypatch.setattr(requests, "get", boom)
    assert delay_model.get_weather(datetime(2026, 1, 1, 8, 0)) == delay_model.DEFAULT_WEATHER


def test_falls_back_on_malformed_response(monkeypatch):
    monkeypatch.setattr(requests, "get", lambda *a, **k: FakeResponse({"unexpected": 1}))
    assert delay_model.get_weather(datetime(2026, 1, 1, 8, 0)) == delay_model.DEFAULT_WEATHER


def test_weather_is_cached_per_day(monkeypatch):
    calls = []

    def fake_get(*args, **kwargs):
        calls.append(1)
        return FakeResponse(hourly_payload())

    monkeypatch.setattr(requests, "get", fake_get)
    delay_model.get_weather(datetime(2026, 1, 1, 8, 0))
    delay_model.get_weather(datetime(2026, 1, 1, 9, 0))
    assert len(calls) == 1


def test_feature_vector_matches_model_input(monkeypatch):
    monkeypatch.setattr(requests, "get", lambda *a, **k: FakeResponse(hourly_payload()))
    features = delay_model.build_features("2026-01-05", "08:00")  # a Monday, rush hour
    assert len(features[0]) == delay_model.model.n_features_in_
    assert features[0][0] == 1  # rush hour


def test_predict_delay_returns_float(monkeypatch):
    monkeypatch.setattr(requests, "get", lambda *a, **k: FakeResponse(hourly_payload()))
    assert isinstance(delay_model.predict_delay("2026-01-05", "08:00"), float)
