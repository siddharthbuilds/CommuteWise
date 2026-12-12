import pytest

from routes.routes import RATING_WEIGHTS, Routes

FIELDS = ("duration", "expenditure", "timedelay", "carbonrate")


def make_route(duration, expenditure, timedelay, carbon, segments=None):
    route = Routes("Bus", [], segments or [], duration, 1, carbon, expenditure)
    route.timedelay = timedelay
    return route


def rate(routes):
    lows = {f: min(getattr(r, f) for r in routes) for f in FIELDS}
    highs = {f: max(getattr(r, f) for r in routes) for f in FIELDS}
    for route in routes:
        route.get_rating(lows, highs)
    return [r.rating for r in routes]


def test_weights_sum_to_one():
    assert sum(RATING_WEIGHTS.values()) == pytest.approx(1)


def test_best_route_on_every_criterion_scores_five():
    best = make_route(10, 5, 1, 0.1)
    worst = make_route(20, 10, 2, 0.2)
    assert rate([best, worst]) == [5.0, 0.0]


def test_better_route_scores_higher():
    ratings = rate([make_route(30, 20, 2, 0.1), make_route(60, 10, 5, 0.3)])
    assert ratings[0] > ratings[1]


def test_single_route_and_ties_do_not_divide_by_zero():
    assert rate([make_route(30, 20, 0, 0)]) == [5.0]
    assert rate([make_route(30, 20, 0, 0), make_route(30, 20, 0, 0)]) == [5.0, 5.0]


class TestDelay:
    segments = [
        {"mode": "bus", "distance": 10},
        {"mode": "metro", "distance": 10},
        {"mode": "walk", "distance": 1},
    ]

    def test_delay_depends_on_mode_and_distance(self):
        route = make_route(30, 10, 0, 0, self.segments)
        route.apply_delay(120)
        # 120 * (10/20 * 1.0 + 10/20 * 0.3 + 0)
        assert route.timedelay == pytest.approx(78)

    def test_walking_only_has_no_delay(self):
        route = make_route(10, 0, 0, 0, [{"mode": "walk", "distance": 2}])
        route.apply_delay(300)
        assert route.timedelay == 0

    def test_negative_prediction_is_ignored(self):
        route = make_route(30, 10, 0, 0, self.segments)
        route.apply_delay(-50)
        assert route.timedelay == 0
