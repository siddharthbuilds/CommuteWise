import pytest

from errors import InvalidInputError, LocationNotFoundError, NoRouteFoundError
from routes import route_functions as rf
from routes.routes import Routes


def make_route(duration, expenditure, carbon, rating):
    route = Routes("Bus", ["A", "B"], [], duration, 5, carbon, expenditure)
    route.timedelay = 0
    route.rating = rating
    return route


def test_badges_mark_best_cheapest_fastest_greenest():
    fast = make_route(10, 30, 0.5, rating=4.0)
    cheap = make_route(30, 5, 0.4, rating=3.0)
    green = make_route(40, 20, 0.1, rating=2.0)
    ordered = rf.get_badges([green, fast, cheap])

    assert ordered[0] is fast and "Best" in fast.badges
    assert "Fastest" in fast.badges
    assert "Cheapest" in cheap.badges
    assert "Greenest" in green.badges
    assert not any("Safest" in r.badges for r in ordered)


class TestGetAllRoutes:
    def test_blank_source_is_rejected(self):
        with pytest.raises(InvalidInputError):
            rf.get_all_routes("  ", "Guindy", "2026-01-01", "09:00")

    @pytest.mark.parametrize("date,time", [("01-01-2026", "09:00"), ("2026-01-01", "9am")])
    def test_bad_datetime_is_rejected(self, date, time):
        with pytest.raises(InvalidInputError):
            rf.get_all_routes("Guindy", "Adyar", date, time)

    def test_unknown_location(self, monkeypatch):
        monkeypatch.setattr(rf, "locate", lambda place: None)
        with pytest.raises(LocationNotFoundError):
            rf.get_all_routes("Nowhere", "Guindy", "2026-01-01", "09:00")

    def test_no_route_found(self, monkeypatch):
        monkeypatch.setattr(rf, "locate", lambda place: [13.0, 80.2])
        monkeypatch.setattr(rf, "get_matching_node", lambda place: None)
        monkeypatch.setattr(rf, "find_routes", lambda *args: [])
        with pytest.raises(NoRouteFoundError):
            rf.get_all_routes("A", "B", "2026-01-01", "09:00")

    def test_success_returns_rated_and_badged_routes(self, monkeypatch):
        raw = {
            "mode": "Bus",
            "stops": ["A", "B"],
            "segments": [{"from": "A", "to": "B", "mode": "bus", "distance": 5}],
            "duration": 20,
            "distance": 5,
            "carbonrate": 0.4,
            "expenditure": 15,
        }
        monkeypatch.setattr(rf, "locate", lambda place: [13.0, 80.2])
        monkeypatch.setattr(rf, "get_matching_node", lambda place: "A")
        monkeypatch.setattr(rf, "find_routes", lambda *args: [dict(raw)])
        monkeypatch.setattr(rf, "predict_delay", lambda date, time: 60.0)

        routes = rf.get_all_routes("A", "B", "2026-01-01", "09:00")

        assert len(routes) == 1
        route = routes[0]
        assert route["timedelay"] == pytest.approx(15.0)   # 60 s * 5 km / 20 km
        assert route["duration"] == pytest.approx(20.25)   # + 15 s expressed in minutes
        assert "Best" in route["badges"]
        assert 0 <= route["rating"] <= 5
