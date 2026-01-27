import sqlite3
import os
from datetime import datetime, timedelta
from typing import Dict, List, Any
from jinja2 import Environment, FileSystemLoader

from src.database import get_db_connection


def get_project_name(path: str) -> str:
    """Extract last 2 segments from project path."""
    if not path:
        return 'unknown'
    parts = path.rstrip('/').split('/')
    return '/'.join(parts[-2:]) if len(parts) >= 2 else parts[-1]


def get_summary_stats(db: sqlite3.Connection) -> Dict[str, Any]:
    """Get aggregate statistics for all sessions."""
    cursor = db.cursor()

    cursor.execute('''
        SELECT
            COUNT(*) as total_sessions,
            (SELECT SUM(input_tokens + output_tokens + cache_read_tokens + cache_creation_tokens)
             FROM messages) as total_tokens,
            SUM(total_cost_usd) as total_cost,
            AVG(CASE WHEN iteration_count > 0
                THEN CAST(correction_count AS FLOAT) / iteration_count
                ELSE 0 END) * 100 as avg_correction_rate
        FROM sessions
    ''')

    row = cursor.fetchone()
    return {
        'total_sessions': row[0] or 0,
        'total_tokens': row[1] or 0,
        'total_cost': round(row[2] or 0, 2),
        'avg_correction_rate': round(row[3] or 0, 1)
    }


def get_daily_tokens(db: sqlite3.Connection, days: int = 14) -> List[Dict[str, Any]]:
    """Get daily token usage for the last N days."""
    cursor = db.cursor()

    cutoff = (datetime.now() - timedelta(days=days)).isoformat()

    cursor.execute('''
        SELECT
            DATE(timestamp) as date,
            SUM(input_tokens + output_tokens + cache_read_tokens + cache_creation_tokens) as tokens
        FROM messages
        WHERE timestamp >= ?
        GROUP BY DATE(timestamp)
        ORDER BY date
    ''', (cutoff,))

    return [{'date': row[0], 'tokens': row[1]} for row in cursor.fetchall()]


def get_language_distribution(db: sqlite3.Connection) -> List[Dict[str, Any]]:
    """Get code distribution by language."""
    cursor = db.cursor()

    cursor.execute('''
        SELECT
            COALESCE(language, 'unknown') as language,
            COUNT(*) as count,
            SUM(line_count) as total_lines
        FROM code_blocks
        GROUP BY language
        ORDER BY total_lines DESC
    ''')

    return [{'language': row[0], 'count': row[1], 'lines': row[2]} for row in cursor.fetchall()]


def get_tool_usage_stats(db: sqlite3.Connection) -> List[Dict[str, Any]]:
    """Get top 5 most used tools."""
    cursor = db.cursor()

    cursor.execute('''
        SELECT
            tool_name,
            COUNT(*) as count
        FROM tool_usages
        WHERE tool_name IN ('Write', 'Edit', 'Bash', 'Read', 'Grep')
        GROUP BY tool_name
        ORDER BY count DESC
        LIMIT 5
    ''')

    return [{'tool': row[0], 'count': row[1]} for row in cursor.fetchall()]


def get_recent_sessions(db: sqlite3.Connection, limit: int = 10) -> List[Dict[str, Any]]:
    """Get list of recent sessions."""
    cursor = db.cursor()

    cursor.execute('''
        SELECT
            s.id,
            s.project_path,
            s.git_branch,
            s.started_at,
            s.ended_at,
            (SELECT SUM(input_tokens + output_tokens + cache_read_tokens + cache_creation_tokens)
             FROM messages WHERE session_id = s.id) as total_tokens,
            s.total_cost_usd,
            s.status
        FROM sessions s
        ORDER BY s.started_at DESC
        LIMIT ?
    ''', (limit,))

    sessions = []
    for row in cursor.fetchall():
        sessions.append({
            'id': row[0],
            'project': get_project_name(row[1]),
            'branch': row[2] or 'N/A',
            'started': datetime.fromisoformat(row[3].replace('Z', '+00:00')).strftime('%Y-%m-%d %H:%M') if row[3] else 'N/A',
            'ended': datetime.fromisoformat(row[4].replace('Z', '+00:00')).strftime('%Y-%m-%d %H:%M') if row[4] else 'Active',
            'tokens': row[5] or 0,
            'cost': round(row[6] or 0, 4),
            'status': row[7]
        })

    return sessions


def get_session_detail(db: sqlite3.Connection, session_id: int) -> Dict[str, Any]:
    """Get full session details including messages and tools."""
    cursor = db.cursor()

    # Session info
    cursor.execute('''
        SELECT
            project_path,
            git_branch,
            started_at,
            ended_at,
            total_input_tokens,
            total_output_tokens,
            total_cost_usd,
            iteration_count,
            correction_count,
            status
        FROM sessions
        WHERE id = ?
    ''', (session_id,))

    session_row = cursor.fetchone()
    if not session_row:
        return None

    # Get actual token counts from messages
    cursor.execute('''
        SELECT
            SUM(input_tokens),
            SUM(output_tokens),
            SUM(cache_read_tokens),
            SUM(cache_creation_tokens)
        FROM messages
        WHERE session_id = ?
    ''', (session_id,))
    token_row = cursor.fetchone()
    total_input = (token_row[0] or 0) + (token_row[2] or 0) + (token_row[3] or 0)
    total_output = token_row[1] or 0

    session = {
        'id': session_id,
        'project': get_project_name(session_row[0]),
        'branch': session_row[1] or 'N/A',
        'started': datetime.fromisoformat(session_row[2].replace('Z', '+00:00')).strftime('%Y-%m-%d %H:%M:%S') if session_row[2] else 'N/A',
        'ended': datetime.fromisoformat(session_row[3].replace('Z', '+00:00')).strftime('%Y-%m-%d %H:%M:%S') if session_row[3] else 'Active',
        'input_tokens': total_input,
        'output_tokens': total_output,
        'total_tokens': total_input + total_output,
        'cost': round(session_row[6], 4),
        'iterations': session_row[7],
        'corrections': session_row[8],
        'status': session_row[9]
    }

    # Messages
    cursor.execute('''
        SELECT
            timestamp,
            type,
            role,
            content,
            thinking,
            input_tokens,
            output_tokens,
            cost_usd,
            is_correction
        FROM messages
        WHERE session_id = ?
        ORDER BY timestamp
    ''', (session_id,))

    messages = []
    for row in cursor.fetchall():
        messages.append({
            'timestamp': datetime.fromisoformat(row[0].replace('Z', '+00:00')).strftime('%H:%M:%S') if row[0] else 'N/A',
            'type': row[1],
            'role': row[2],
            'content': (row[3][:100] + '...') if row[3] and len(row[3]) > 100 else (row[3] or ''),
            'thinking': row[4],
            'input_tokens': row[5],
            'output_tokens': row[6],
            'cost': round(row[7], 6),
            'is_correction': bool(row[8])
        })

    session['messages'] = messages

    # Tool usage
    cursor.execute('''
        SELECT
            tool_name,
            COUNT(*) as count
        FROM tool_usages
        WHERE session_id = ?
        GROUP BY tool_name
        ORDER BY count DESC
    ''', (session_id,))

    session['tools'] = [{'name': row[0], 'count': row[1]} for row in cursor.fetchall()]

    return session


def generate_dashboard(output_dir: str):
    """Generate HTML dashboard and session detail pages."""
    from pathlib import Path

    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    with get_db_connection() as db:
        # Setup Jinja2
        templates_dir = os.path.join(os.path.dirname(__file__), '..', 'templates')
        env = Environment(loader=FileSystemLoader(templates_dir))

        # Main dashboard
        dashboard_template = env.get_template('dashboard.html')

        stats = get_summary_stats(db)
        daily_tokens = get_daily_tokens(db)
        languages = get_language_distribution(db)
        tools = get_tool_usage_stats(db)
        sessions = get_recent_sessions(db)

        dashboard_html = dashboard_template.render(
            stats=stats,
            daily_tokens=daily_tokens,
            languages=languages,
            tools=tools,
            sessions=sessions,
            generated_at=datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        )

        index_path = output_path / 'index.html'
        with open(index_path, 'w') as f:
            f.write(dashboard_html)

        # Session detail pages
        session_template = env.get_template('session_detail.html')

        for session in sessions:
            detail = get_session_detail(db, session['id'])
            if detail:
                session_html = session_template.render(session=detail)
                with open(output_path / f'session_{session["id"]}.html', 'w') as f:
                    f.write(session_html)

    return index_path


if __name__ == '__main__':
    output = os.path.expanduser('~/apps/claude-audit/output')
    generate_dashboard(output)
