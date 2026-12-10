#!/usr/bin/env bash
# Respaldo completo: base de datos (pg_dump -Fc) + filestore (adjuntos).
# Uso: scripts/backup.sh [etiqueta]   -> imprime la carpeta del respaldo
# shellcheck source=scripts/lib.sh
source "$(dirname "$0")/lib.sh"
umask 077
label="${1:-manual}"
dest="backups/$(date -u +%Y%m%dT%H%M%SZ)-${label}"
mkdir -p "$dest"
chmod 700 backups "$dest"

dc up -d db >/dev/null
log "Respaldando base $DB_NAME -> $dest" >&2
dc exec -T db pg_dump -U "$DB_USER" -Fc --no-owner "$DB_NAME" > "$dest/db.dump"

log "Respaldando filestore" >&2
dc run --rm --no-deps -T --entrypoint sh odoo -c \
    "cd /var/lib/odoo/filestore 2>/dev/null && [ -d '$DB_NAME' ] && tar -czf - '$DB_NAME' || true" \
    > "$dest/filestore.tgz"

{
    echo "env=$ERP_ENV"
    echo "db=$DB_NAME"
    echo "image=${ERP_IMAGE:-unknown}"
    echo "created=$(date -u +%FT%TZ)"
} > "$dest/meta"
(cd "$dest" && sha256sum db.dump filestore.tgz > SHA256SUMS)

retention="${BACKUP_RETENTION_DAYS:-14}"
find backups -mindepth 1 -maxdepth 1 -type d -mtime "+$retention" -exec rm -rf {} + 2>/dev/null || true
echo "$dest"
