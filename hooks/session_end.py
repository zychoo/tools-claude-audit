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
            f.write(f"[{datetime.now().isoformat()}] session_end: {msg}\n")
    except:
        pass

try:
    data = json.load(sys.stdin)

    conn = sqlite3.connect(DB_PATH)

    conn.execute(
        "UPDATE sessions SET status = ?, ended_at = ? WHERE session_id = ?",
        ("completed", datetime.now().isoformat(), data["session_id"])
    )
    conn.commit()
    conn.close()

except Exception as e:
    log_error(f"Error: {e}")

sys.exit(0)
