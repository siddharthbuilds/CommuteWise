from pathlib import Path
DATABASE_DIR = Path(__file__).resolve().parent

import json
import heapq
from math import radians, sin, cos, sqrt, atan2, floor
from database.graph_finder import graph
from database.node_finder import node_mode

with open(DATABASE_DIR / "all_coords.json", "r") as f:
    all_coords = json.load(f)

def haversine(lat1, lon1, lat2, lon2):
    R = 6371
    dlat = radians(lat2 - lat1)
    dlon = radians(lon2 - lon1)
    a = (
        sin(dlat / 2) ** 2
        + cos(radians(lat1))
        * cos(radians(lat2))
        * sin(dlon / 2) ** 2
    )
    c = 2 * atan2(sqrt(a), sqrt(1 - a))
    return R * c

class GridIndex:
    """Uniform lat/lon grid for fast "stops within X km" queries."""

    KM_PER_DEGREE = 111.0

    def __init__(self, coords, cell_degrees=0.005):
        self.coords = coords
        self.cell = cell_degrees
        self.cells = {}
        for node, (lat, lon) in coords.items():
            self.cells.setdefault(self._key(lat, lon), []).append(node)

    def _key(self, lat, lon):
        return (floor(lat / self.cell), floor(lon / self.cell))

    def within(self, lat, lon, radius_km):
        """Return [(distance_km, node)] for stops within radius_km of the point."""
        dlat = radius_km / self.KM_PER_DEGREE
        dlon = radius_km / (self.KM_PER_DEGREE * max(cos(radians(lat)), 0.01))
        min_i, min_j = self._key(lat - dlat, lon - dlon)
        max_i, max_j = self._key(lat + dlat, lon + dlon)
        found = []
        for i in range(min_i, max_i + 1):
            for j in range(min_j, max_j + 1):
                for node in self.cells.get((i, j), ()):
                    nlat, nlon = self.coords[node]
                    d = haversine(lat, lon, nlat, nlon)
                    if d <= radius_km:
                        found.append((d, node))
        return found


def nearest_nodes(
    lat,
    lon,
    all_coords,
    k=5,
    max_radius=1.5,
    index=None
):
    if index is not None:
        nearby = sorted(index.within(lat, lon, max_radius))
        if nearby:
            return [node for _, node in nearby[:k]]

    # Nothing within max_radius (or no index): scan everything for the closest.
    distances = sorted(
        (haversine(lat, lon, nlat, nlon), node)
        for node, (nlat, nlon) in all_coords.items()
    )
    nearby = [node for d, node in distances if d <= max_radius]
    if nearby:
        return nearby[:k]
    return [node for _, node in distances[:k]]


def build_weighted_graph(graph, all_coords, node_mode):
    weighted_graph = {}
    for node in graph:
        weighted_graph[node] = []
        lat1, lon1 = all_coords[node]
        for neighbour in graph[node]:
            lat2, lon2 = all_coords[neighbour]
            distance = haversine(lat1, lon1, lat2, lon2)
            distance = max(distance, 0.05)
            weighted_graph[node].append({
                "to": neighbour,
                "distance": distance,
                "cost": distance,
                "mode": node_mode[node]
            })
    return weighted_graph

def add_transfer_edges(weighted_graph, all_coords, node_mode, radius_km=0.25):
    """Connect nearby stops of different modes with walking edges."""
    nodes = list(weighted_graph.keys())
    position = {node: i for i, node in enumerate(nodes)}
    index = GridIndex({node: all_coords[node] for node in nodes})
    transfer_count = 0
    for node_a in nodes:
        lat1, lon1 = all_coords[node_a]
        mode_a = node_mode.get(node_a)
        # Each pair is handled once, from the node that comes first in `nodes`.
        neighbours = sorted(
            (position[node_b], distance, node_b)
            for distance, node_b in index.within(lat1, lon1, radius_km)
            if position[node_b] > position[node_a]
        )
        for _, distance, node_b in neighbours:
            if mode_a == node_mode.get(node_b):
                continue
            weighted_graph[node_a].append({"to": node_b, "distance": distance, "cost": distance, "mode": "walk"})
            weighted_graph[node_b].append({"to": node_a, "distance": distance, "cost": distance, "mode": "walk"})
            transfer_count += 1
    print("Transfer edges:", transfer_count)
    return weighted_graph

def dijkstra(graph, source, destination, penalties=None):
    distances = {node: float("inf") for node in graph}
    parent = {}
    distances[source] = 0
    pq = [(0, source)]
    while pq:
        current_dist, current_node = heapq.heappop(pq)
        if current_dist > distances[current_node]:
            continue
        if current_node == destination:
            break
        for edge in graph[current_node]:
            neighbour = edge["to"]
            cost = edge["cost"]
            if penalties:
                cost *= penalties.get((current_node, neighbour), 1.0)
            weight = cost
            if edge["mode"] == "walk":
                weight = max(cost, 0.05) * 3
            new_dist = current_dist + weight
            if new_dist < distances[neighbour]:
                distances[neighbour] = new_dist
                parent[neighbour] = (current_node, edge)
                heapq.heappush(pq, (new_dist, neighbour))
    if destination not in parent:
        return None
    segments = []
    current = destination
    while current != source:
        prev_node, edge = parent[current]
        segments.append((prev_node, current, edge["mode"], edge["distance"]))
        current = prev_node
    segments.reverse()
    return segments, distances[destination]

def explain_route(segments):
    total_walk = total_bus = total_rail = total_metro = transfers = 0
    previous_mode = None
    print("\nROUTE\n")
    for start, end, mode, distance in segments:
        print(f"{start} -> {end}")
        print(f"Mode: {mode}")
        display_distance = max(distance, 0.05) if mode == "walk" else distance
        print(f"Distance: {display_distance} km\n")
        if previous_mode and previous_mode != mode:
            transfers += 1
        previous_mode = mode
        if mode == "walk":   total_walk  += max(distance, 0.05)
        elif mode == "bus":  total_bus   += distance
        elif mode == "rail": total_rail  += distance
        elif mode == "metro":total_metro += distance
    print("Summary\n-------")
    print("Walking:", round(total_walk, 2), "km")
    print("Bus:",     round(total_bus, 2),  "km")
    print("Rail:",    round(total_rail, 2), "km")
    print("Metro:",   round(total_metro, 2),"km")
    print("Transfers:", transfers)

def route_nodes(segments):
    nodes = [segments[0][0]]
    for _, end, _, _ in segments:
        nodes.append(end)
    return nodes

def summarise_route(segments, distance, score):

    total_walk = 0
    total_bus = 0
    total_rail = 0
    total_metro = 0
    transfers = 0

    previous_mode = None
    stops = []

    for start, end, mode, dist in segments:

        # build stop list
        if not stops:
            stops.append(start)

        stops.append(end)

        # transfer counting
        if (
            previous_mode
            and previous_mode != mode
            and mode != "walk"
        ):
            transfers += 1

        previous_mode = mode

        # distance breakdown
        if mode == "walk":
            total_walk += max(dist, 0.05)

        elif mode == "bus":
            total_bus += dist

        elif mode == "rail":
            total_rail += dist

        elif mode == "metro":
            total_metro += dist

    
    duration = round(
        total_metro / 35 * 60
        + total_rail / 40 * 60
        + total_bus / 18 * 60
        + total_walk / 4 * 60
    )

    
    cost = round(
        total_metro * 3.2
        + total_rail * 2
        + total_bus * 2.5
        + transfers * 5
        + 10,2)
   
    route_modes = []

    if total_metro > 0:
        route_modes.append("Metro")

    if total_rail > 0:
        route_modes.append("Rail")

    if total_bus > 0:
        route_modes.append("Bus")

    mode_label = (
        " + ".join(route_modes)
        if route_modes
        else "Walk"
    )
    carbon = round(
    total_walk * 0 +
    total_metro * 30 +
    total_rail * 40 +
    total_bus * 80,
    2
    )
    carbon=carbon/1000
    duration = min(duration, 160)
    return {
        "distance": round(distance, 2),
        "score": round(score, 2),

        "mode": mode_label,
        "duration": duration,
        "carbonrate":carbon,
        "expenditure": cost,
        "stops_count": len(stops),
        "stops": stops,
        "segments": [
            {
                "from": start,
                "to": end,
                "mode": mode,
                "distance": round(dist, 2)
            }
            for start, end, mode, dist in segments
        ]
    }

def get_candidate_routes(weighted_graph, source, destination, k=10):
    """Find up to k alternative routes by penalising edges used by earlier ones.

    The shared graph is never modified: penalties live in a per-call dict, so no
    copy of the graph is needed.
    """
    penalties = {}
    routes = []
    for _ in range(k):
        result = dijkstra(weighted_graph, source, destination, penalties)
        if result is None:
            break
        segments, distance = result
        routes.append((segments, distance))
        path_nodes = route_nodes(segments)
        for a, b in zip(path_nodes, path_nodes[1:]):
            penalties[(a, b)] = penalties.get((a, b), 1.0) * 1.5

    return routes

# Search effort per request: nearby start/end stops tried, and alternatives per pair.
CANDIDATE_STOPS = 3
ROUTES_PER_PAIR = 4
MAX_RESULTS = 10

def find_routes(
    source_lat,
    source_lon,
    dest_lat,
    dest_lon,
    source_node=None,
    dest_node=None
):

    # A matched stop that is not part of the transit graph cannot be routed from.
    if source_node not in weighted_graph:
        source_node = None
    if dest_node not in weighted_graph:
        dest_node = None

    if source_node:
        source_candidates = [source_node]
    else:
        source_candidates = nearest_nodes(
            source_lat,
            source_lon,
            routable_coords,
            k=CANDIDATE_STOPS,
            index=routable_index
        )

    if dest_node:
        destination_candidates = [dest_node]
    else:
        destination_candidates = nearest_nodes(
            dest_lat,
            dest_lon,
            routable_coords,
            k=CANDIDATE_STOPS,
            index=routable_index
        )

    all_routes = []

    for src in source_candidates:
        for dst in destination_candidates:

            routes = get_candidate_routes(
                weighted_graph,
                src,
                dst,
                k=ROUTES_PER_PAIR
            )

            for segments, distance in routes:

                final_lat, final_lon = all_coords[dst]

                destination_error = haversine(
                    final_lat,
                    final_lon,
                    dest_lat,
                    dest_lon
                )

                score = (
                    distance
                    + destination_error * 5
                )

                route = summarise_route(
                    segments,
                    distance,
                    score
                )

                all_routes.append(route)

    # sort by score
    all_routes.sort(
        key=lambda x: x["score"]
    )

    # The same journey can be reached from several start/end stop pairs; keep
    # only the best-scored copy of each distinct path.
    unique_routes = []
    seen = set()
    for route in all_routes:
        signature = (
            tuple(route["stops"]),
            tuple(seg["mode"] for seg in route["segments"]),
        )
        if signature in seen:
            continue
        seen.add(signature)
        unique_routes.append(route)

    return unique_routes[:MAX_RESULTS]

weighted_graph = build_weighted_graph(graph, all_coords, node_mode)
weighted_graph = add_transfer_edges(weighted_graph, all_coords, node_mode)





# Only stops that are part of the transit graph can start or end a route.
routable_coords = {node: all_coords[node] for node in weighted_graph}
routable_index = GridIndex(routable_coords)
