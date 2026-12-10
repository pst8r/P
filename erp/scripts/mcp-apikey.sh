#!/usr/bin/env bash
# Genera una API key de Odoo para que un agente (servidor MCP) opere como ese
# usuario. Se ejecuta en el servidor del entorno. La clave se muestra UNA vez.
#   scripts/mcp-apikey.sh <login> [días_de_validez]     (por defecto 90 días)
# Alternativa sin consola: en Odoo, Preferencias -> Seguridad de la cuenta -> Nueva API key.
# shellcheck source=scripts/lib.sh
source "$(dirname "$0")/lib.sh"
login="${1:?Uso: scripts/mcp-apikey.sh <login> [días]}"
days="${2:-90}"
[[ "$days" =~ ^[0-9]+$ ]] || die "Días inválidos: $days"
dc up -d db >/dev/null
dc run --rm --no-deps -T -e MCP_LOGIN="$login" -e MCP_DAYS="$days" odoo \
    odoo shell -d "$DB_NAME" --no-http --log-level=warn 2>/dev/null <<'PY'
import datetime, os
login, days = os.environ["MCP_LOGIN"], int(os.environ["MCP_DAYS"])
user = env["res.users"].search([("login", "=", login)], limit=1)
if not user:
    print(f"ERROR: no existe el usuario {login}")
else:
    expires = datetime.datetime.now() + datetime.timedelta(days=days)
    key = env["res.users.apikeys"].with_user(user)._generate(None, f"Agente Claude (MCP) {expires:%Y-%m-%d}", expires)
    env.cr.commit()
    print(f"ODOO_API_KEY={key}")
    print(f"# usuario: {user.name} <{login}>  caduca: {expires:%Y-%m-%d}")
PY
