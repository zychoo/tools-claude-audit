# Claude Audit Dashboard

Audyt sesji Claude Code. Python/SQLite/Jinja2/Chart.js.

## Komendy
```bash
bin/claude-audit-ingest --force && bin/claude-audit-dashboard
```

## Pliki
- Dane: ~/.claude/projects/*.jsonl → data/metrics.db → output/*.html
- Parser: src/parser.py, src/ingest.py
- Dashboard: src/dashboard.py

Przed zadaniem przeczytaj CONTEXT.md
