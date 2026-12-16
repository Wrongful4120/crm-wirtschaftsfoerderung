#!/bin/sh
# Startet das CRM im Container: Datenbank vorbereiten, Demo-Daten einmalig laden, Server starten.
set -e

echo "Warte auf die Datenbank ..."
python - <<'PY'
import os, time
import psycopg
url = os.environ["DATABASE_URL"].replace("postgres://", "postgresql://", 1)
for _ in range(60):
    try:
        psycopg.connect(url).close()
        break
    except Exception:
        time.sleep(1)
else:
    raise SystemExit("Datenbank nicht erreichbar")
PY

python manage.py migrate --noinput
# Legt Konfiguration und Demo-Daten nur an, wenn noch keine Unternehmen existieren.
python manage.py demo_daten
python manage.py demo_kontakte

echo ""
echo "============================================================"
echo " CRM läuft: http://localhost:8000"
echo " Testpostfach (Mailpit): http://localhost:8025"
echo "============================================================"
exec gunicorn config.wsgi:application --bind 0.0.0.0:8000 --workers 3 --access-logfile -
