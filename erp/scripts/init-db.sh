#!/usr/bin/env bash
# Crea e inicializa la base de datos del entorno (solo si está vacía):
# instala biz_base + ODOO_EXTRA_MODULES. Uso: scripts/init-db.sh [--demo]
# shellcheck source=scripts/lib.sh
source "$(dirname "$0")/lib.sh"
demo=()
[[ "${1:-}" == "--demo" ]] && demo=(--with-demo)
[[ "$ERP_ENV" == prod && ${#demo[@]} -gt 0 ]] && die "No se cargan datos demo en producción"

dc up -d db
if db_initialized; then
    log "La base $DB_NAME ya está inicializada; nada que hacer."
    exit 0
fi
modules="biz_base${ODOO_EXTRA_MODULES:+,$ODOO_EXTRA_MODULES}"
log "Inicializando $DB_NAME con: $modules"
odoo_run -d "$DB_NAME" -i "$modules" "${demo[@]}" --stop-after-init --load-language=es_MX
set_admin_password
log "Listo. Arranca con: scripts/erp.sh up -d"
