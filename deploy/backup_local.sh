#!/usr/bin/env bash
# Snapshot PostgreSQL Lokal (dijalankan 13:00 & 21:30 WIB di Mini Gateway)
set -euo pipefail

BACKUP_DIR="${BACKUP_LOCAL_DIR:-/var/backups/synchtech}"
DB_URL="${DATABASE_URL:?DATABASE_URL wajib diset}"
RETENTION_DAYS="${BACKUP_RETENTION_DAYS:-14}"
STAMP="$(date +%Y%m%d_%H%M%S)"
OUT_FILE="${BACKUP_DIR}/synchtech_${STAMP}.dump"

mkdir -p "${BACKUP_DIR}"

# Konversi SQLAlchemy DSN (postgresql+psycopg://) menjadi libpq DSN (postgresql://)
PG_DSN="${DB_URL/postgresql+psycopg:\/\//postgresql://}"

pg_dump --format=custom --no-owner --no-acl "${PG_DSN}" -f "${OUT_FILE}"
find "${BACKUP_DIR}" -type f -name "synchtech_*.dump" -mtime "+${RETENTION_DAYS}" -delete

echo "Snapshot lokal tersimpan: ${OUT_FILE}"
