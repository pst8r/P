#!/bin/bash
# Genera /tmp/odoo.conf a partir de la plantilla del entorno (dev|test|prod)
# sustituyendo ${VARIABLES} con el entorno del contenedor, y delega en el
# entrypoint oficial de Odoo.
set -euo pipefail
: "${ERP_ENV:=dev}"
template="/etc/odoo/templates/${ERP_ENV}.conf"
if [[ ! -f "$template" ]]; then
    echo "ERP_ENV='${ERP_ENV}' no válido (usa dev, test o prod)" >&2
    exit 1
fi
python3 /usr/local/bin/render_config.py "$template" "$ODOO_RC"
exec /entrypoint.sh "$@"
