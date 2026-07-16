import heapq
from app.db.sqlite_client import get_sqlite_conn


def get_metro_route(source_name: str, destination_name: str):
    """
    Computes the shortest route (based on travel time) between the source and
    destination metro stations using Dijkstra's algorithm.
    Reads station, connection, and interchange graphs dynamically from SQLite.

    The graph contains two edge types:
      - connections: train-track edges between adjacent stations on the same line
                     weight = travel_time_minutes, cost = fare_inr
      - interchanges: walking-transfer edges between different lines at the same
                      physical station; weight = transfer_time_minutes, cost = 0
    """
    with get_sqlite_conn() as conn:

        # ── 1. Load all stations ──────────────────────────────────────────────
        rows = conn.execute("SELECT id, name, line FROM stations").fetchall()
        if not rows:
            raise ValueError("Station data not found in SQLite database.")

        # id → (name, line)
        station_map = {row["id"]: {"name": row["name"], "line": row["line"]} for row in rows}

        # Collect all station IDs that match the source / destination name
        # (a name may appear on multiple lines, e.g. "Esplanade" on Blue/Green/Purple)
        source_ids = [sid for sid, s in station_map.items() if s["name"].lower() == source_name.lower()]
        dest_ids   = [sid for sid, s in station_map.items() if s["name"].lower() == destination_name.lower()]

        if not source_ids:
            raise ValueError(f"Station '{source_name}' not found in the metro network.")
        if not dest_ids:
            raise ValueError(f"Station '{destination_name}' not found in the metro network.")

        # ── 2. Build adjacency list ───────────────────────────────────────────
        # graph[node_id] = list of (neighbour_id, travel_time, fare, edge_type)
        graph: dict[int, list] = {sid: [] for sid in station_map}

        # Train-track edges (connections)
        conn_rows = conn.execute(
            "SELECT station_a_id, station_b_id, travel_time_minutes, fare_inr FROM connections"
        ).fetchall()
        for r in conn_rows:
            a, b = r["station_a_id"], r["station_b_id"]
            t, f = r["travel_time_minutes"], r["fare_inr"]
            graph[a].append((b, t, f, "train"))
            # connections are already stored bidirectionally in the DB,
            # but guard against missing reverse rows just in case
            graph[b].append((a, t, f, "train"))

        # Walking-transfer edges (interchanges)
        inter_rows = conn.execute(
            "SELECT station_from_id, station_to_id, transfer_time_minutes FROM interchanges"
        ).fetchall()
        for r in inter_rows:
            frm, to = r["station_from_id"], r["station_to_id"]
            t = r["transfer_time_minutes"]
            graph[frm].append((to, t, 0, "interchange"))
            graph[to].append((frm, t, 0, "interchange"))

        # ── 3. Dijkstra (multi-source → multi-destination) ───────────────────
        # State: (total_time, total_fare, node_id, path_list)
        # path_list holds (node_id, edge_type_that_led_here)

        INF = float("inf")
        dist  = {sid: INF for sid in station_map}  # best time to reach sid
        fares = {sid: 0   for sid in station_map}  # accumulated fare at best path

        # Priority queue entries: (time, fare, node_id, path)
        heap = []
        for sid in source_ids:
            dist[sid] = 0
            heapq.heappush(heap, (0, 0, sid, [(sid, "start")]))

        came_from: dict[int, list] = {}   # node_id → full path to that node

        while heap:
            cur_time, cur_fare, cur_node, path = heapq.heappop(heap)

            # Skip stale heap entries
            if cur_time > dist[cur_node]:
                continue

            # Record the path that got us here
            came_from[cur_node] = path

            # Early exit if we reached any destination node
            if cur_node in dest_ids:
                break

            for (neighbour, edge_time, edge_fare, edge_type) in graph[cur_node]:
                new_time = cur_time + edge_time
                new_fare = cur_fare + edge_fare

                if new_time < dist[neighbour]:
                    dist[neighbour] = new_time
                    fares[neighbour] = new_fare
                    new_path = path + [(neighbour, edge_type)]
                    heapq.heappush(heap, (new_time, new_fare, neighbour, new_path))

        # ── 4. Pick the best destination node ────────────────────────────────
        reachable_dests = [(dist[d], d) for d in dest_ids if dist[d] < INF]
        if not reachable_dests:
            raise ValueError(
                f"No route found between '{source_name}' and '{destination_name}'. "
                "The stations may not be connected in the current network."
            )

        best_time, best_dest = min(reachable_dests, key=lambda x: x[0])
        best_path = came_from[best_dest]          # list of (node_id, edge_type)
        total_fare = fares[best_dest]

        # ── 5. Build the ordered itinerary ───────────────────────────────────
        ordered_itinerary = []
        interchange_count = 0

        for i, (node_id, edge_type) in enumerate(best_path):
            s = station_map[node_id]
            is_interchange = edge_type == "interchange"
            if is_interchange:
                interchange_count += 1

            # Determine what line the passenger is transferring TO
            transfer_to = None
            if is_interchange and i + 1 < len(best_path):
                next_node_id = best_path[i + 1][0]
                transfer_to = station_map[next_node_id]["line"]

            ordered_itinerary.append({
                "station_name": s["name"],
                "line": s["line"],
                "is_interchange": is_interchange,
                "transfer_to": transfer_to,
            })

        # ── 6. Assemble final response ────────────────────────────────────────
        return {
            "route_summary": {
                "source": source_name,
                "destination": destination_name,
                "total_travel_time_minutes": best_time,
                "total_fare_inr": total_fare,
                "interchanges_count": interchange_count,
                "total_stations": len(best_path),
            },
            "ordered_itinerary": ordered_itinerary,
        }