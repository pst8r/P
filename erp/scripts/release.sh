#!/usr/bin/env bash
# Prepara una versión: actualiza VERSION y la versión de los módulos propios.
#   scripts/release.sh 1.2.0
# Después: añade la entrada en CHANGELOG.md, abre PR, y tras el merge etiqueta:
#   git tag erp-v1.2.0-rc.1 && git push origin erp-v1.2.0-rc.1   # -> pruebas
#   git tag erp-v1.2.0      && git push origin erp-v1.2.0        # -> producción
set -euo pipefail
cd "$(dirname "$0")/.."
version="${1:?Uso: scripts/release.sh X.Y.Z}"
[[ "$version" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || { echo "Versión inválida: usa X.Y.Z (SemVer)"; exit 1; }
odoo_series="$(sed -nE 's/^FROM odoo:([0-9]+\.[0-9]+).*/\1/p' Dockerfile)"
echo "$version" > VERSION
for manifest in addons/*/__manifest__.py; do
    sed -i -E "s/(\"version\": \")[^\"]+(\")/\1${odoo_series}.${version}\2/" "$manifest"
done
grep -q "^## \[$version\]" CHANGELOG.md || echo "Recuerda añadir la sección ## [$version] en CHANGELOG.md"
echo "VERSION=$version | módulos=${odoo_series}.${version}"
