# Claude Audit

System monitorowania i analizy logów Claude API.

## Wymagania

- Python 3.8+
- jinja2

## Instalacja

```bash
# Instalacja zależności
pip install -r requirements.txt

# Nadaj uprawnienia wykonywania
chmod +x bin/*
chmod +x cron/setup.sh
```

## Konfiguracja

### 1. Dodanie bin/ do PATH

Dodaj do `~/.bashrc` lub `~/.zshrc`:

```bash
export PATH="$HOME/apps/claude-audit/bin:$PATH"
```

Załaduj zmiany:

```bash
source ~/.bashrc  # lub ~/.zshrc
```

### 2. Konfiguracja crona (automatyczne odświeżanie)

```bash
./cron/setup.sh
```

Skrypt dodaje zadanie cron uruchamiające `claude-audit-refresh` co godzinę.

Logi w: `~/apps/claude-audit/logs/cron.log`

### 3. Uruchomienie jako systemd service (opcjonalnie)

```bash
# Kopiuj service file
mkdir -p ~/.config/systemd/user
cp systemd/claude-audit.service ~/.config/systemd/user/

# Włącz i uruchom
systemctl --user enable claude-audit.service
systemctl --user start claude-audit.service

# Status
systemctl --user status claude-audit.service
```

## Użycie

### Ręczne polecenia

```bash
# Import nowych logów
claude-audit-ingest

# Wygeneruj dashboard
claude-audit-dashboard

# Odśwież (ingest + dashboard)
claude-audit-refresh

# Uruchom serwer HTTP (http://localhost:20217)
claude-audit-serve
```

### Dostęp do dashboardu

Po uruchomieniu `claude-audit-serve` lub systemd service:

```
http://localhost:20217
```

## Struktura katalogów

```
claude-audit/
├── bin/              # Wykonywalne skrypty
├── src/              # Kod źródłowy Python
├── templates/        # Szablony Jinja2
├── data/             # Baza SQLite (ignorowane w git)
├── output/           # Wygenerowany HTML (ignorowane w git)
├── logs/             # Logi (ignorowane w git)
├── cron/             # Konfiguracja cron
└── systemd/          # Konfiguracja systemd
```

## Troubleshooting

### Cron nie działa

```bash
# Sprawdź czy wpis istnieje
crontab -l | grep claude-audit

# Sprawdź logi
tail -f ~/apps/claude-audit/logs/cron.log

# Ręczny test
~/apps/claude-audit/bin/claude-audit-refresh
```

### Systemd service nie startuje

```bash
# Sprawdź logi
journalctl --user -u claude-audit.service -f

# Restart
systemctl --user restart claude-audit.service
```

### Dashboard nie generuje się

```bash
# Sprawdź czy dane istnieją
ls -lh data/

# Sprawdź logi podczas generowania
claude-audit-dashboard

# Sprawdź czy katalog output/ istnieje
ls -lh output/
```

### Port 20217 zajęty

Edytuj `bin/claude-audit-serve` i zmień port na inny (np. 20218).
