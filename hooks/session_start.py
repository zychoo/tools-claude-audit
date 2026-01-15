#!/usr/bin/env python3
import sys
import json
import sqlite3
from pathlib import Path
from datetime import datetime

DB_PATH = Path.home() / "apps" / "claude-audit" / "claude_sessions.db"
LOG_PATH = Path.home() / "apps" / "claude-audit" / "hooks" / "hooks.log"

def log_error(msg):
    try:
        with open(LOG_PATH, "a") as f:
            f.write(f"[{datetime.now().isoformat()}] session_start: {msg}\n")
    except:
        pass

def init_db(conn):
    conn.execute("""
        CREATE TABLE IF NOT EXISTS sessions (
            session_id TEXT PRIMARY KEY,
            cwd TEXT,
            started_at TEXT,
            ended_at TEXT,
            status TEXT,
            model TEXT
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS tool_usages (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT,
            tool_name TEXT,
            tool_input TEXT,
            timestamp TEXT,
            FOREIGN KEY (session_id) REFERENCES sessions(session_id)
        )
    """)
    conn.commit()

try:
    data = json.load(sys.stdin)

    conn = sqlite3.connect(DB_PATH)
    init_db(conn)

    conn.execute(
        "INSERT OR REPLACE INTO sessions (session_id, cwd, started_at, status) VALUES (?, ?, ?, ?)",
        (data["session_id"], data.get("cwd", ""), data.get("timestamp", datetime.now().isoformat()), "active")
    )
    conn.commit()
    conn.close()

except Exception as e:
    log_error(f"Error: {e}")

sys.exit(0)
