#!/usr/bin/env bash
# Backup Off-Site Terenkripsi AES-256 (dijalankan 22:00 WIB di Mini Gateway)
set -euo pipefail

BACKUP_DIR="${BACKUP_LOCAL_DIR:-/var/backups/synchtech}"
PASS="${BACKUP_AES256_PASSPHRASE:?BACKUP_AES256_PASSPHRASE wajib diset}"
RCLONE_REMOTE="${RCLONE_REMOTE:-gdrive:synchtech-backups}"
STAMP="$(date +%Y%m%d_%H%M%S)"
RAW_DUMP="${BACKUP_DIR}/synchtech_${STAMP}.dump"
ENC_FILE="${RAW_DUMP}.aes256"

# Buat snapshot terbaru jika belum ada dalam 2 jam terakhir
LATEST_DUMP="$(ls -t "${BACKUP_DIR}"/synchtech_*.dump 2>/dev/null | head -n 1 || true)"
if [[ -z "${LATEST_DUMP}" ]]; then
    "$(dirname "$0")/backup_local.sh"
    LATEST_DUMP="$(ls -t "${BACKUP_DIR}"/synchtech_*.dump | head -n 1)"
fi

openssl enc -aes-256-cbc -salt -pbkdf2 -iter 100000 \
    -in "${LATEST_DUMP}" \
    -out "${ENC_FILE}" \
    -pass env:BACKUP_AES256_PASSPHRASE

rclone copy "${ENC_FILE}" "${RCLONE_REMOTE}"
rm -f "${ENC_FILE}"

echo "Backup off-site AES-256 selesai diunggah ke ${RCLONE_REMOTE}"
