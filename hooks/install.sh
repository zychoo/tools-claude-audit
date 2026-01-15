#!/bin/bash

HOOKS_DIR="$HOME/apps/claude-audit/hooks"

# Make scripts executable
chmod +x "$HOOKS_DIR"/*.py

cat << 'EOF'
=== Claude Code Hooks Installation ===

1. Otwórz ~/.claude/settings.json

2. Dodaj sekcję "hooks" (lub rozszerz istniejącą):

{
  "hooks": {
    "sessionStart": "python3 ~/apps/claude-audit/hooks/session_start.py",
    "postTool": "python3 ~/apps/claude-audit/hooks/post_tool.py",
    "sessionEnd": "python3 ~/apps/claude-audit/hooks/session_end.py"
  }
}

3. Zapisz i uruchom ponownie Claude Code

4. Test:
   claude "Hello"

5. Sprawdź logi:
   cat ~/apps/claude-audit/hooks/hooks.log
   sqlite3 ~/apps/claude-audit/claude_sessions.db "SELECT * FROM sessions ORDER BY started_at DESC LIMIT 5;"

===

Baza danych będzie automatycznie utworzona przy pierwszym uruchomieniu.

EOF
