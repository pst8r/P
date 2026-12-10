# shellcheck shell=bash
# Funciones comunes. Los scripts se ejecutan desde la carpeta erp/ (local) o
# desde DEPLOY_PATH (servidor), donde viven compose*.yaml y .env.
set -euo pipefail

ERP_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ERP_ROOT"

log()  { printf '\033[1;34m[erp]\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33m[erp]\033[0m %s\n' "$*" >&2; }
die()  { printf '\033[1;31m[erp]\033[0m %s\n' "$*" >&2; exit 1; }

[[ -f .env ]] || die "No existe $ERP_ROOT/.env (copia env/<entorno>.env.example)"
set -a
# shellcheck disable=SC1091
source .env
# shellcheck disable=SC1091
[[ -f .release.env ]] && source .release.env
set +a
: "${ERP_ENV:?ERP_ENV no definido en .env}"
case "$ERP_ENV" in dev|test|prod) ;; *) die "ERP_ENV debe ser dev, test o prod" ;; esac
: "${DB_USER:=odoo}"

ENV_FILES=(--env-file .env)
[[ -f .release.env ]] && ENV_FILES+=(--env-file .release.env)

COMPOSE_FILES=(-f compose.yaml -f "compose.${ERP_ENV}.yaml")
[[ "$ERP_ENV" == dev && "${ERP_HOT_RELOAD:-0}" == 1 ]] && COMPOSE_FILES+=(-f compose.local.yaml)

dc() { docker compose "${ENV_FILES[@]}" "${COMPOSE_FILES[@]}" "$@"; }

# Ejecuta un comando odoo one-off con la imagen indicada en ERP_IMAGE.
odoo_run() { dc run --rm --no-deps -T odoo odoo "$@"; }

db_initialized() {
    dc exec -T db psql -U "$DB_USER" -d "$DB_NAME" -tAc \
        "SELECT 1 FROM information_schema.tables WHERE table_name='ir_module_module'" 2>/dev/null | grep -q 1
}

wait_healthy() {
    local timeout="${1:-180}" cid status
    cid="$(dc ps -q odoo)"
    [[ -n "$cid" ]] || return 1
    for ((i = 0; i < timeout; i += 5)); do
        status="$(docker inspect -f '{{.State.Health.Status}}' "$cid" 2>/dev/null || echo unknown)"
        [[ "$status" == healthy ]] && return 0
        sleep 5
    done
    warn "Odoo no quedó healthy en ${timeout}s (estado: $status)"
    return 1
}

# Primera instalación: Odoo crea el usuario admin con contraseña "admin".
# Si .env define ERP_ADMIN_PASSWORD, se reemplaza de inmediato.
set_admin_password() {
    if [[ -z "${ERP_ADMIN_PASSWORD:-}" ]]; then
        [[ "$ERP_ENV" == prod ]] && die "Define ERP_ADMIN_PASSWORD en .env antes de instalar producción"
        warn "ERP_ADMIN_PASSWORD no definido: el usuario admin queda con contraseña 'admin'"
        return 0
    fi
    dc run --rm --no-deps -T odoo odoo shell -d "$DB_NAME" --no-http --log-level=warn >/dev/null <<'PY'
import os
env.ref("base.user_admin").password = os.environ["ERP_ADMIN_PASSWORD"]
env.cr.commit()
PY
    log "Contraseña del usuario admin establecida desde ERP_ADMIN_PASSWORD"
}
