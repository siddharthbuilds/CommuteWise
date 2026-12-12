import json
import random

import pytest

from database.dijkstra import (
    GridIndex,
    add_transfer_edges,
    dijkstra,
    get_candidate_routes,
    haversine,
    nearest_nodes,
)


def edge(to, distance, mode="bus"):
    return {"to": to, "distance": distance, "cost": distance, "mode": mode}


@pytest.fixture
def diamond():
    """A -> D via B (short) or via C (longer)."""
    return {
        "A": [edge("B", 1), edge("C", 1.2)],
        "B": [edge("A", 1), edge("D", 1)],
        "C": [edge("A", 1.2), edge("D", 1.2)],
        "D": [edge("B", 1), edge("C", 1.2)],
    }


class TestHaversine:
    def test_same_point_is_zero(self):
        assert haversine(13.08, 80.27, 13.08, 80.27) == 0

    def test_one_degree_of_longitude_at_equator(self):
        assert haversine(0, 0, 0, 1) == pytest.approx(111.19, abs=0.1)

    def test_is_symmetric(self):
        assert haversine(13.0, 80.2, 13.1, 80.3) == pytest.approx(
            haversine(13.1, 80.3, 13.0, 80.2)
        )


class TestDijkstra:
    def test_finds_shortest_path(self, diamond):
        segments, distance = dijkstra(diamond, "A", "D")
        assert [s[0] for s in segments] + [segments[-1][1]] == ["A", "B", "D"]
        assert distance == pytest.approx(2)

    def test_unreachable_returns_none(self):
        graph = {"A": [], "B": []}
        assert dijkstra(graph, "A", "B") is None

    def test_walking_is_penalised(self):
        graph = {
            "A": [edge("B", 1, "walk"), edge("C", 2)],
            "B": [edge("D", 1)],
            "C": [edge("D", 2)],
            "D": [],
        }
        segments, _ = dijkstra(graph, "A", "D")
        # Walking costs 3x, so the 4 km bus path beats 1 km walk + 1 km bus.
        assert [s[1] for s in segments] == ["C", "D"]


class TestCandidateRoutes:
    def test_returns_alternatives_without_touching_graph(self, diamond):
        before = json.dumps(diamond)
        routes = get_candidate_routes(diamond, "A", "D", k=2)
        assert len(routes) == 2
        first, second = (
            [s[1] for s in segments] for segments, _ in routes
        )
        assert first != second
        assert json.dumps(diamond) == before

    def test_stops_when_no_route(self):
        assert get_candidate_routes({"A": [], "B": []}, "A", "B", k=3) == []


class TestTransferEdges:
    def test_links_close_stops_of_different_modes_only(self):
        coords = {
            "metro1": (13.0000, 80.0000),
            "bus1": (13.0010, 80.0000),    # ~110 m away, different mode
            "bus2": (13.0012, 80.0000),    # ~130 m away, same mode as bus1
            "far_rail": (13.1000, 80.0000),
        }
        modes = {"metro1": "metro", "bus1": "bus", "bus2": "bus", "far_rail": "rail"}
        graph = {name: [] for name in coords}
        add_transfer_edges(graph, coords, modes)

        assert {e["to"] for e in graph["metro1"]} == {"bus1", "bus2"}
        assert {e["to"] for e in graph["bus1"]} == {"metro1"}
        assert graph["far_rail"] == []
        assert all(e["mode"] == "walk" for e in graph["metro1"])


class TestGridIndex:
    def test_matches_brute_force(self):
        rng = random.Random(7)
        coords = {
            f"n{i}": (rng.uniform(12.9, 13.2), rng.uniform(80.1, 80.4))
            for i in range(300)
        }
        index = GridIndex(coords)
        for _ in range(50):
            lat, lon = rng.uniform(12.9, 13.2), rng.uniform(80.1, 80.4)
            for radius in (0.25, 1.5):
                expected = sorted(
                    (haversine(lat, lon, *c), n)
                    for n, c in coords.items()
                    if haversine(lat, lon, *c) <= radius
                )
                assert sorted(index.within(lat, lon, radius)) == expected

    def test_nearest_nodes_orders_by_distance(self):
        coords = {"near": (13.001, 80.0), "mid": (13.005, 80.0), "far": (13.5, 80.0)}
        result = nearest_nodes(13.0, 80.0, coords, k=2, index=GridIndex(coords))
        assert result == ["near", "mid"]

    def test_nearest_nodes_falls_back_when_nothing_in_range(self):
        coords = {"a": (14.0, 80.0), "b": (15.0, 80.0)}
        assert nearest_nodes(13.0, 80.0, coords, k=1, index=GridIndex(coords)) == ["a"]
