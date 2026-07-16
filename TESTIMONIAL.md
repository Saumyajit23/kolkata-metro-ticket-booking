# TESTIMONIAL.md

## Overall Approach

My strategy was to read the entire codebase before writing a single line. I mapped out the data flow end-to-end — SQLite → graph engine → FastAPI routes → React frontend — then identified all broken links in that chain before fixing anything. This top-down understanding prevented me from making fixes in isolation that would break something else downstream.

## How I Understood the Project

I began with the schema documentation (`sqlite_ddl_description.md`) to understand the graph model: stations as nodes, connections as directed train-track edges with time and fare weights, and interchanges as walking-transfer edges between lines at the same physical location. This directly informed the Dijkstra implementation. I then read `routes.py`, `graph_engine.py`, and `sqlite_client.py` together as a unit, since they form a single request pipeline.

## Bugs Encountered During Setup

### Bug 1 — SQLite DB Path Resolution (`sqlite_client.py`)
**Problem:** `Path(__file__).resolve() / "metadatagraph.db"` is incorrect on two counts: calling `.resolve()` on a file returns the file itself, not its parent directory, so appending a filename produces an invalid path. Additionally, the filename `metadatagraph.db` doesn't match the actual file `metadata_graph.db` (missing underscore).  
**Fix:** Changed to `Path(__file__).resolve().parent / "metadata_graph.db"`.

### Bug 2 — CORS Origin Mismatch (`main.py`)
**Problem:** `allow_origins` was set to `["http://localhost:3000"]` but the Vite dev server runs on port `5173`. Every API request from the frontend would be blocked by the browser's CORS policy.  
**Fix:** Added `"http://localhost:5173"` to the allowed origins list (kept 3000 as fallback).

### Bug 3 — `/allstations` Endpoint Not Implemented (`routes.py`)
**Problem:** The handler body contained only `pass`, returning `None` instead of station data.  
**Fix:** Implemented the handler using `get_sqlite_conn()` to query `SELECT id, name, line FROM stations`.

### Bug 4 — Dijkstra Not Implemented (`graph_engine.py`)
**Problem:** `get_metro_route()` was entirely empty (`pass`).  
**Fix:** Implemented full Dijkstra's algorithm with multi-source/multi-destination support to handle stations that appear on multiple lines (e.g. Esplanade on Blue, Green, Purple).

### Bug 5 — Missing `sqlalchemy` Dependency (`requirements.txt`)
**Problem:** `postgres_client.py` uses SQLAlchemy extensively (`create_engine`, `sessionmaker`, ORM models) but `sqlalchemy` was absent from `requirements.txt`. The backend would crash on import.  
**Fix:** Added `sqlalchemy>=2.0.0` to requirements. Also added `apscheduler` for the cron scheduler worker.

### Bug 6 — Wrong API Port in Frontend (`api.js`)
**Problem:** `baseURL` pointed to `http://localhost:8080/api` but uvicorn is configured to run on port `8000`.  
**Fix:** Changed to `http://localhost:8000/api`.

### Bug 7 — Malformed DATABASE_URL in `.env.example`
**Problem:** `localhost5432` is missing the colon separator — should be `localhost:5432`.  
**Fix:** Updated `.env.example` and ensured `.env` uses the correct format.

## Challenges Faced

The main algorithmic challenge was handling interchange stations correctly. Stations like "Esplanade" exist as three separate nodes (one per line) in the graph. A naive Dijkstra treating station names as node IDs would collapse these into one node and lose transfer costs. The solution was to run Dijkstra on station IDs (not names), with multi-source initialization across all IDs matching the source name, and pick the best-time destination among all IDs matching the destination name.

## Assumptions Made

- The `connections` table already stores edges in both directions (as documented), so I added a guard for reverse edges but did not duplicate them aggressively.
- Interchange fare is zero — passengers do not pay extra for line transfers, only walking time is added.
- The `metadata_graph.db` file is present in `backend/app/db/` as the config suggests.
- `apscheduler` is the library used by `cron_scheduler.py` based on the import patterns typical for FastAPI background workers.

## Improvements I Would Make Given More Time

1. **Caching the graph in memory** — Currently the full graph is re-loaded from SQLite on every `/route` request. Loading it once at startup into an in-memory adjacency list would dramatically reduce latency.
2. **Return line-change details in itinerary** — The current response flags interchange nodes; I would enhance this to include platform numbers and estimated walking distances.
3. **Input fuzzy matching** — Station name lookup is currently case-insensitive exact match. A fuzzy search (e.g. Levenshtein distance) would handle typos gracefully.
4. **Unit tests** — Add `pytest` tests for the Dijkstra engine covering same-line routes, multi-interchange routes, unreachable stations, and same source/destination edge cases.
5. **Environment-based CORS** — Move allowed origins to an environment variable rather than hardcoding them.
6. **Full route modal view** — Added a "View Full Route" modal to display the complete station itinerary without scroll constraints, improving readability for long routes with multiple interchanges.