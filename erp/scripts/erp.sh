#!/usr/bin/env bash
# Atajo de docker compose para el entorno definido en .env.
#   scripts/erp.sh up -d        scripts/erp.sh logs -f odoo
#   scripts/erp.sh ps           scripts/erp.sh down
# shellcheck source=scripts/lib.sh
source "$(dirname "$0")/lib.sh"
dc "$@"
