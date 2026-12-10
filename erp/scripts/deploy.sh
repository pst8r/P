#!/usr/bin/env bash
# Despliega una imagen ya construida y probada en este servidor.
# Lo invoca GitHub Actions por SSH, pero también se puede correr a mano.
#
#   scripts/deploy.sh ghcr.io/<owner>/p-erp:1.2.0
#
# Pasos: pull -> respaldo -> actualizar módulos con la imagen nueva -> arrancar
# -> health check. Si algo falla tras tocar la base, restaura el respaldo y
# vuelve a la imagen anterior (rollback automático).
# shellcheck source=scripts/lib.sh
source "$(dirname "$0")/lib.sh"
new_image="${1:?Uso: scripts/deploy.sh <imagen:tag>}"
prev_image="${ERP_IMAGE:-}"
history=deploy-history.log

log "Entorno: $ERP_ENV | anterior: ${prev_image:-ninguna} | nueva: $new_image"
docker pull -q "$new_image" >/dev/null 2>&1 \
    || docker image inspect "$new_image" >/dev/null 2>&1 \
    || die "No se pudo obtener la imagen $new_image"

odoo_base() { docker run --rm --entrypoint cat "$1" /etc/odoo/ODOO_BASE 2>/dev/null || true; }

write_release() { printf 'ERP_IMAGE=%s\n' "$1" > .release.env; }

backup_dir=""
dc up -d db
if [[ -n "$prev_image" ]] && db_initialized; then
    log "Deteniendo Odoo para un respaldo consistente"
    dc stop odoo
    backup_dir="$(scripts/backup.sh "pre-deploy")"
fi

rollback() {
    warn "Despliegue fallido: iniciando rollback"
    if [[ -n "$prev_image" ]]; then
        write_release "$prev_image"
        export ERP_IMAGE="$prev_image"
        [[ -n "$backup_dir" ]] && scripts/restore.sh "$backup_dir" --yes
        dc up -d
        if wait_healthy 180; then
            warn "Rollback completado a $prev_image"
        else
            warn "Rollback sin health check OK: revisa a mano"
        fi
    fi
    echo "$(date -u +%FT%TZ) FAIL $ERP_ENV $new_image (rollback a ${prev_image:-n/a})" >> "$history"
    exit 1
}

export ERP_IMAGE="$new_image"
dc up -d db

if ! db_initialized; then
    log "Base vacía: primera instalación"
    dc stop odoo 2>/dev/null || true
    modules="biz_base${ODOO_EXTRA_MODULES:+,$ODOO_EXTRA_MODULES}"
    [[ "$ERP_ENV" == prod && -z "${ERP_ADMIN_PASSWORD:-}" ]] && die "Define ERP_ADMIN_PASSWORD en .env"
    odoo_run -d "$DB_NAME" -i "$modules" --stop-after-init --load-language=es_MX || rollback
    set_admin_password || rollback
else
    # Si cambió la versión base de Odoo (parches de seguridad) se actualiza todo;
    # si no, solo los módulos propios.
    modules="${ERP_UPDATE_MODULES:-biz_base}"
    if [[ -n "$prev_image" && "$(odoo_base "$prev_image")" != "$(odoo_base "$new_image")" ]]; then
        log "Cambió la base de Odoo: $(odoo_base "$prev_image") -> $(odoo_base "$new_image")"
        modules=all
    fi
    log "Actualizando módulos: $modules"
    dc stop odoo
    odoo_run -d "$DB_NAME" -u "$modules" --stop-after-init || rollback
fi

write_release "$new_image"
dc up -d --remove-orphans
wait_healthy 240 || rollback

echo "$(date -u +%FT%TZ) OK   $ERP_ENV $new_image" >> "$history"
log "Desplegado $new_image en $ERP_ENV"
docker image prune -f >/dev/null || true
