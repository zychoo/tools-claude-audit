import argparse
import json
import sqlite3
from pathlib import Path
from typing import Set, Dict, Any, List
from collections import defaultdict

from .database import get_db_connection, init_db
from .parser import find_jsonl_files, parse_jsonl_file, extract_code_blocks, detect_correction, categorize_code, extract_role, extract_content, extract_usage, extract_tool_uses, is_relevant_entry, extract_thinking


def get_processed_sessions(conn: sqlite3.Connection) -> Set[str]:
    """Return set of session IDs already in database."""
    cursor = conn.cursor()
    cursor.execute("SELECT DISTINCT session_id FROM sessions")
    return {row[0] for row in cursor.fetchall()}


def ingest_session(conn: sqlite3.Connection, jsonl_path: Path, processed_sessions: Set[str], verbose: bool = False) -> Dict[str, int]:
    """Process single JSONL file and insert data."""
    import logging
    logger = logging.getLogger(__name__)

    stats = {"messages": 0, "code_blocks": 0, "tool_usages": 0, "errors": 0, "new_sessions": 0}

    # Collect all entries from file
    entries = list(parse_jsonl_file(jsonl_path))
    if not entries:
        return stats

    # Group entries by sessionId (ignore entries without sessionId)
    sessions_data = defaultdict(list)
    for entry in entries:
        session_id = entry.get("sessionId")
        if session_id:
            sessions_data[session_id].append(entry)

    if not sessions_data:
        return stats

    cursor = conn.cursor()

    for session_id, messages in sessions_data.items():
        if not messages:
            continue

        # Skip already processed sessions
        if session_id in processed_sessions:
            if verbose:
                logger.debug(f"Skipping already processed session {session_id}")
            continue

        # Session metadata
        first_msg = messages[0]
        last_msg = messages[-1]

        # Find first message with cwd/gitBranch (skip file-history-snapshot)
        project_path = session_id
        git_branch = None
        for msg in messages:
            if msg.get("cwd"):
                project_path = msg.get("cwd")
            if not git_branch and msg.get("gitBranch"):
                git_branch = msg.get("gitBranch")
        started_at = first_msg.get("timestamp", 0)
        ended_at = last_msg.get("timestamp")

        # Insert/update session
        cursor.execute("SELECT id FROM sessions WHERE session_id = ?", (session_id,))
        existing = cursor.fetchone()

        if existing:
            db_session_id = existing[0]
            cursor.execute('''
                UPDATE sessions SET ended_at = ?, git_branch = ?, project_path = ?
                WHERE id = ?
            ''', (ended_at, git_branch, project_path, db_session_id))
        else:
            cursor.execute('''
                INSERT INTO sessions (session_id, project_path, git_branch, started_at, ended_at)
                VALUES (?, ?, ?, ?, ?)
            ''', (session_id, project_path, git_branch, started_at, ended_at))
            db_session_id = cursor.lastrowid
            stats["new_sessions"] += 1

        # Filter out irrelevant entries (file-history-snapshot, system, meta, etc.)
        messages = [m for m in messages if is_relevant_entry(m)]

        # Process messages
        max_input = 0  # Track max cumulative input_tokens (context size)
        total_output = 0
        total_cost = 0.0
        correction_count = 0
        iteration_count = sum(1 for m in messages if m.get("type") == "assistant")

        for msg in messages:
            msg_type = msg.get("type", "unknown")
            msg_data = msg.get("message", {})
            role = extract_role(msg)
            content = extract_content(msg)
            thinking = extract_thinking(msg)
            content_raw = msg_data.get("content", "")
            timestamp = msg.get("timestamp", 0)

            usage = msg_data.get("usage", {})
            raw_input_tokens = usage.get("input_tokens", 0)
            raw_output_tokens = usage.get("output_tokens", 0)
            cache_read = usage.get("cache_read_input_tokens", 0)
            cache_creation = usage.get("cache_creation_input_tokens", 0)

            # Extract aggregated token usage for assistant messages
            token_usage = extract_usage(msg)
            input_tokens = token_usage["input_tokens"]
            output_tokens = token_usage["output_tokens"]

            if verbose and (input_tokens or output_tokens):
                logger.debug(f"Message {msg_type}/{role}: in={input_tokens} out={output_tokens} (raw_in={raw_input_tokens} cache_read={cache_read} cache_create={cache_creation})")

            # Cost calculation (Claude 3.5 Sonnet pricing) - optional for Pro users
            cost = 0.0
            if raw_input_tokens or raw_output_tokens:
                cost = (raw_input_tokens * 3.0 / 1_000_000 +
                        raw_output_tokens * 15.0 / 1_000_000 +
                        cache_read * 0.3 / 1_000_000 +
                        cache_creation * 3.75 / 1_000_000)

            is_correction = 1 if detect_correction(content) else 0
            if is_correction:
                correction_count += 1

            max_input = max(max_input, input_tokens)  # input_tokens is cumulative
            total_output += output_tokens
            total_cost += cost

            if verbose and (input_tokens or output_tokens):
                logger.debug(f"  Running totals: max_in={max_input} out={total_output} cost=${total_cost:.4f}")

            # Insert message
            cursor.execute('''
                INSERT INTO messages (
                    session_id, timestamp, type, role, content, thinking,
                    input_tokens, output_tokens, cache_read_tokens, cache_creation_tokens,
                    cost_usd, is_correction
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (db_session_id, timestamp, msg_type, role, content, thinking,
                  input_tokens, output_tokens, cache_read, cache_creation, cost, is_correction))

            msg_id = cursor.lastrowid
            stats["messages"] += 1

            # Extract text content for code blocks
            text_content = ""
            if isinstance(content_raw, str):
                text_content = content_raw
            elif isinstance(content_raw, list):
                text_parts = [block.get("text", "") for block in content_raw
                             if isinstance(block, dict) and block.get("type") == "text"]
                text_content = "\n".join(text_parts)

            # Extract code blocks from assistant messages
            if role == "assistant" and text_content:
                blocks = extract_code_blocks(text_content)
                for block in blocks:
                    lang = block.get("language", "unknown")
                    code = block.get("code", "")
                    lines = code.count('\n') + 1
                    category = categorize_code(code, lang, text_content)

                    cursor.execute('''
                        INSERT INTO code_blocks (message_id, language, code, line_count, category)
                        VALUES (?, ?, ?, ?, ?)
                    ''', (msg_id, lang, code, lines, category))
                    stats["code_blocks"] += 1

            # Extract tool usages
            tool_uses = extract_tool_uses(msg)
            for tool in tool_uses:
                tool_name = tool.get("name", "unknown")
                tool_input = json.dumps(tool.get("input", {}))
                success = 1  # tool_use is the request, always successful

                cursor.execute('''
                    INSERT INTO tool_usages (
                        message_id, session_id, tool_name, tool_input, success, timestamp
                    ) VALUES (?, ?, ?, ?, ?, ?)
                ''', (msg_id, db_session_id, tool_name, tool_input, success, timestamp))
                stats["tool_usages"] += 1

        # Update session totals
        if verbose:
            logger.debug(f"\nUpdating session {db_session_id} with totals: max_in={max_input} out={total_output} cost=${total_cost:.4f}")

        cursor.execute('''
            UPDATE sessions SET
                total_input_tokens = ?,
                total_output_tokens = ?,
                total_cost_usd = ?,
                iteration_count = ?,
                correction_count = ?,
                status = 'completed'
            WHERE id = ?
        ''', (max_input, total_output, total_cost, iteration_count, correction_count, db_session_id))

    return stats


def ingest_all(force: bool = False, verbose: bool = False) -> Dict[str, int]:
    """Process all JSONL files."""
    if verbose:
        import logging
        logging.getLogger(__name__).setLevel(logging.DEBUG)
        logging.getLogger('src.parser').setLevel(logging.DEBUG)
    stats = {
        "new_sessions": 0,
        "new_messages": 0,
        "new_code_blocks": 0,
        "new_tool_usages": 0,
        "errors": 0
    }

    jsonl_files = find_jsonl_files()
    print(f"Found {len(jsonl_files)} JSONL files")

    with get_db_connection() as conn:
        processed = set() if force else get_processed_sessions(conn)

        for jsonl_path in jsonl_files:
            print(f"Processing {jsonl_path.name}...")
            try:
                file_stats = ingest_session(conn, jsonl_path, processed, verbose)
                stats["new_messages"] += file_stats["messages"]
                stats["new_code_blocks"] += file_stats["code_blocks"]
                stats["new_tool_usages"] += file_stats["tool_usages"]
                stats["new_sessions"] += file_stats["new_sessions"]
                stats["errors"] += file_stats["errors"]

            except Exception as e:
                print(f"Error processing {jsonl_path.name}: {e}")
                stats["errors"] += 1

    return stats


def main():
    parser = argparse.ArgumentParser(description="Ingest Claude JSONL logs into database")
    parser.add_argument("--force", action="store_true", help="Re-import all files from scratch")
    parser.add_argument("--verbose", action="store_true", help="Enable verbose logging")
    args = parser.parse_args()

    print("Initializing database...")
    init_db()

    print("Starting ingestion...")
    stats = ingest_all(force=args.force, verbose=args.verbose)

    print("\n=== Ingestion Complete ===")
    print(f"New sessions: {stats['new_sessions']}")
    print(f"New messages: {stats['new_messages']}")
    print(f"New code blocks: {stats['new_code_blocks']}")
    print(f"New tool usages: {stats['new_tool_usages']}")
    print(f"Errors: {stats['errors']}")


if __name__ == "__main__":
    main()
