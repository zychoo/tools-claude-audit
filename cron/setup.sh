#!/bin/bash
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
LOG_DIR="$PROJECT_DIR/logs"

mkdir -p "$LOG_DIR"

# Dodaj wpis do crona
CRON_LINE="0 * * * * $PROJECT_DIR/bin/claude-audit-refresh >> $LOG_DIR/cron.log 2>&1"

# Sprawdź czy wpis już istnieje
if crontab -l 2>/dev/null | grep -F "claude-audit-refresh" > /dev/null; then
    echo "Cron entry already exists"
else
    (crontab -l 2>/dev/null; echo "$CRON_LINE") | crontab -
    echo "Cron entry added: every hour"
fi

# Dodaj rotację logów
LOGROTATE_CONF="/etc/logrotate.d/claude-audit"
if [ -w /etc/logrotate.d ]; then
    sudo tee "$LOGROTATE_CONF" > /dev/null <<EOF
$LOG_DIR/cron.log {
    daily
    rotate 7
    missingok
    notifempty
    compress
    delaycompress
    copytruncate
}
EOF
    echo "Logrotate configured: $LOGROTATE_CONF"
else
    echo "Warning: Cannot write to /etc/logrotate.d (requires sudo)"
    echo "Manual logrotate config needed for log rotation"
fi

echo "Setup complete"
