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
            f.write(f"[{datetime.now().isoformat()}] post_tool: {msg}\n")
    except:
        pass

try:
    data = json.load(sys.stdin)

    conn = sqlite3.connect(DB_PATH)

    tool_input = data.get("tool_input", {})
    if isinstance(tool_input, dict):
        tool_input = json.dumps(tool_input)
    elif not isinstance(tool_input, str):
        tool_input = str(tool_input)

    conn.execute(
        "INSERT INTO tool_usages (session_id, tool_name, tool_input, timestamp) VALUES (?, ?, ?, ?)",
        (
            data.get("session_id", "unknown"),
            data.get("tool_name", "unknown"),
            tool_input,
            data.get("timestamp", datetime.now().isoformat())
        )
    )
    conn.commit()
    conn.close()

except Exception as e:
    log_error(f"Error: {e}")

sys.exit(0)
