import pytest
from fastapi.testclient import TestClient

import main
from errors import LocationNotFoundError, NoRouteFoundError

client = TestClient(main.app)

VALID = {
    "source": "Guindy",
    "destination": "Adyar",
    "date": "2026-01-05",
    "time": "08:30",
}


def test_home():
    response = client.get("/api/home")
    assert response.status_code == 200


def test_routes_success(monkeypatch):
    monkeypatch.setattr(main, "get_all_routes", lambda *args: [{"mode": "Bus"}])
    response = client.post("/api/routes", json=VALID)
    assert response.status_code == 200
    assert response.json() == {"routes": [{"mode": "Bus"}]}


def test_input_is_trimmed_before_routing(monkeypatch):
    seen = {}

    def fake(source, destination, date, time):
        seen["args"] = (source, destination)
        return []

    monkeypatch.setattr(main, "get_all_routes", fake)
    client.post("/api/routes", json={**VALID, "source": "  Guindy  "})
    assert seen["args"] == ("Guindy", "Adyar")


@pytest.mark.parametrize(
    "override",
    [
        {"source": ""},
        {"source": "   "},
        {"destination": "x" * 201},
        {"date": "05-01-2026"},
        {"date": "2026-02-30"},
        {"time": "8am"},
        {"time": "25:00"},
    ],
)
def test_invalid_input_is_rejected(monkeypatch, override):
    monkeypatch.setattr(main, "get_all_routes", lambda *args: pytest.fail("should not run"))
    response = client.post("/api/routes", json={**VALID, **override})
    assert response.status_code == 422


def test_missing_field_is_rejected():
    body = {k: v for k, v in VALID.items() if k != "time"}
    assert client.post("/api/routes", json=body).status_code == 422


@pytest.mark.parametrize(
    "error",
    [LocationNotFoundError("Could not find 'X'."), NoRouteFoundError("No route.")],
)
def test_route_errors_become_http_errors(monkeypatch, error):
    def raise_error(*args):
        raise error

    monkeypatch.setattr(main, "get_all_routes", raise_error)
    response = client.post("/api/routes", json=VALID)
    assert response.status_code == error.status_code
    assert response.json()["detail"] == error.message


def test_cors_allows_configured_origin_only():
    allowed = main.cors_origins[0]
    ok = client.get("/api/home", headers={"Origin": allowed})
    assert ok.headers.get("access-control-allow-origin") == allowed

    blocked = client.get("/api/home", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in blocked.headers
