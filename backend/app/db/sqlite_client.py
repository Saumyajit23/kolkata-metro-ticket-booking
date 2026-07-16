import sqlite3
from pathlib import Path
from contextlib import contextmanager

# __file__ is backend/app/db/sqlite_client.py
# metadata_graph.db sits in the same folder: backend/app/db/
DB_PATH = Path(__file__).resolve().parent / "metadata_graph.db"

@contextmanager
def get_sqlite_conn():
    if not DB_PATH.exists():
        raise FileNotFoundError(f"SQLite database not found at: {DB_PATH}")

    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row

    try:
        yield conn
    finally:
        conn.close()