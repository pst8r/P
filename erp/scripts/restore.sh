#!/usr/bin/env bash
# Restaura un respaldo (carpeta creada por backup.sh) en la base del entorno.
# En dev y test la base se NEUTRALIZA (sin correos, crons ni cobros reales),
# así puedes copiar un respaldo de producción a pruebas con seguridad.
# Uso: scripts/restore.sh backups/<carpeta> [--yes]
# shellcheck source=scripts/lib.sh
source "$(dirname "$0")/lib.sh"
src="${1:?Uso: scripts/restore.sh backups/<carpeta> [--yes]}"
[[ -f "$src/db.dump" ]] || die "No encuentro $src/db.dump"
(cd "$src" && sha256sum -c --quiet SHA256SUMS) || die "Checksum inválido en $src"

if [[ "${2:-}" != "--yes" ]]; then
    read -r -p "Esto REEMPLAZA la base $DB_NAME ($ERP_ENV). Escribe el nombre de la base para continuar: " answer
    [[ "$answer" == "$DB_NAME" ]] || die "Cancelado"
fi

log "Deteniendo Odoo"
dc stop odoo nginx 2>/dev/null || dc stop odoo
dc up -d db
dc exec -T db psql -U "$DB_USER" -d postgres -v ON_ERROR_STOP=1 -c \
    "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname='$DB_NAME' AND pid <> pg_backend_pid();" >/dev/null
dc exec -T db dropdb -U "$DB_USER" --if-exists "$DB_NAME"
dc exec -T db createdb -U "$DB_USER" "$DB_NAME"
log "Restaurando base"
dc exec -T db pg_restore -U "$DB_USER" -d "$DB_NAME" --no-owner --exit-on-error < "$src/db.dump"

log "Restaurando filestore"
dc run --rm --no-deps -T --entrypoint sh odoo -c \
    "mkdir -p /var/lib/odoo/filestore && cd /var/lib/odoo/filestore && rm -rf '$DB_NAME' && { tar -xzf - 2>/dev/null || true; }" \
    < "$src/filestore.tgz"
src_db="$(sed -n 's/^db=//p' "$src/meta" 2>/dev/null || true)"
if [[ -n "$src_db" && "$src_db" != "$DB_NAME" ]]; then
    dc run --rm --no-deps -T --entrypoint sh odoo -c \
        "cd /var/lib/odoo/filestore && [ -d '$src_db' ] && mv '$src_db' '$DB_NAME' || true"
fi

if [[ "$ERP_ENV" != prod ]]; then
    log "Neutralizando base ($ERP_ENV)"
    odoo_run neutralize -d "$DB_NAME"
fi
dc up -d
log "Restauración terminada"
