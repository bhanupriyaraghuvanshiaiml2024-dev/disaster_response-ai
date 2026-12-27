import json
import sqlite3
from datetime import datetime

DB_PATH = "disasters.db"


def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_connection()
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS incidents (
            incident_id TEXT PRIMARY KEY,
            data_json TEXT NOT NULL
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS archived_incidents (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            archived_at TEXT NOT NULL,
            incident_id TEXT NOT NULL,
            data_json TEXT NOT NULL
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS discarded_noise (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            data_json TEXT NOT NULL
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS app_state (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        )
    """)

    conn.commit()
    conn.close()


def save_incident(incident: dict):
    conn = get_connection()
    conn.execute(
        "INSERT OR REPLACE INTO incidents (incident_id, data_json) VALUES (?, ?)",
        (incident["incident_id"], json.dumps(incident))
    )
    conn.commit()
    conn.close()


def load_incidents() -> list:
    conn = get_connection()
    rows = conn.execute("SELECT data_json FROM incidents").fetchall()
    conn.close()
    return [json.loads(r["data_json"]) for r in rows]


def save_noise(noise_list: list):
    conn = get_connection()
    conn.execute("DELETE FROM discarded_noise")
    for item in noise_list:
        conn.execute(
            "INSERT INTO discarded_noise (data_json) VALUES (?)",
            (json.dumps(item),)
        )
    conn.commit()
    conn.close()


def load_noise() -> list:
    conn = get_connection()
    rows = conn.execute("SELECT data_json FROM discarded_noise").fetchall()
    conn.close()
    return [json.loads(r["data_json"]) for r in rows]


def save_sim_index(index: int):
    conn = get_connection()
    conn.execute(
        "INSERT OR REPLACE INTO app_state (key, value) VALUES ('sim_index', ?)",
        (str(index),)
    )
    conn.commit()
    conn.close()


def load_sim_index() -> int:
    conn = get_connection()
    row = conn.execute("SELECT value FROM app_state WHERE key = 'sim_index'").fetchone()
    conn.close()
    return int(row["value"]) if row else 0


def clear_db():
    """Archives current incidents before clearing the active dashboard."""
    conn = get_connection()
    now = datetime.now().isoformat()

    rows = conn.execute("SELECT incident_id, data_json FROM incidents").fetchall()
    for r in rows:
        conn.execute(
            "INSERT INTO archived_incidents (archived_at, incident_id, data_json) VALUES (?, ?, ?)",
            (now, r["incident_id"], r["data_json"])
        )

    conn.execute("DELETE FROM incidents")
    conn.execute("DELETE FROM discarded_noise")
    conn.execute("INSERT OR REPLACE INTO app_state (key, value) VALUES ('sim_index', '0')")
    conn.commit()
    conn.close()


def load_archived_incidents() -> list:
    """Returns all previously archived incidents from past runs."""
    conn = get_connection()
    rows = conn.execute(
        "SELECT archived_at, data_json FROM archived_incidents ORDER BY id DESC"
    ).fetchall()
    conn.close()
    result = []
    for r in rows:
        inc = json.loads(r["data_json"])
        inc["archived_at"] = r["archived_at"]
        result.append(inc)
    return result