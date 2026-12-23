#! /usr/bin/env sh

echo "Running inside /app/prestart.sh..."

echo "Running migrations..."
python db_migration.py
echo "Migrations are done."

echo "Starting scheduler..."
python ./scheduler.py &

echo "prestart.sh finished."
