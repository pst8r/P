#!/usr/bin/env bash
# Corre las pruebas de los módulos propios sobre una base nueva y desechable,
# igual que en GitHub Actions. Uso: scripts/ci-test.sh [imagen]  (por defecto p-erp:local)
set -euo pipefail
cd "$(dirname "$0")/.."
image="${1:-p-erp:local}"
modules="$(find addons -mindepth 2 -maxdepth 2 -name __manifest__.py -printf '%h\n' | xargs -n1 basename | sort | paste -sd,)"
tags="$(echo "$modules" | sed 's/[^,]*/\/&/g')"
tmp="$(mktemp -d)"

# compose.yaml inyecta erp/.env en el contenedor: lo sustituimos por uno de CI
# y restauramos el tuyo al terminar.
[[ -f .env ]] && cp .env "$tmp/env.bak"
cat > .env <<ENV
ERP_ENV=dev
DB_NAME=erp_ci
DB_PASSWORD=ci-only
ODOO_ADMIN_PASSWORD=ci-only
ENV
dcci() { ERP_IMAGE="$image" docker compose -p erp-ci --env-file .env -f compose.yaml -f compose.dev.yaml "$@"; }
# shellcheck disable=SC2317,SC2329  # se invoca vía trap (código según versión de shellcheck)
cleanup() {
    dcci down -v >/dev/null 2>&1 || true
    if [[ -f "$tmp/env.bak" ]]; then cp "$tmp/env.bak" .env; else rm -f .env; fi
    rm -rf "$tmp"
}
trap cleanup EXIT

echo "Probando módulos: $modules (imagen $image)"
set +e
dcci run --rm -T odoo odoo -d erp_ci -i "$modules" --test-tags "$tags" --stop-after-init 2>&1 | tee "$tmp/test.log"
rc=${PIPESTATUS[0]}
set -e
# Además del código de salida, cualquier ERROR/CRITICAL en el log rompe el build.
if grep -qE " (ERROR|CRITICAL) " "$tmp/test.log"; then
    echo "::error::Se encontraron errores en el log de Odoo"
    grep -E " (ERROR|CRITICAL) " "$tmp/test.log"
    rc=1
fi
[[ $rc -eq 0 ]] && echo "Pruebas OK"
exit "$rc"
