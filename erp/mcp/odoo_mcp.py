#!/usr/bin/env python3
"""Servidor MCP (stdio) para operar Odoo 19 desde agentes de Claude.

Habla con Odoo por la API externa JSON-2 (``POST /json/2/<modelo>/<método>``)
autenticándose con la API key de un usuario de Odoo, así que **todas las
reglas de acceso de Odoo se aplican**: el agente solo ve y hace lo que ese
usuario puede ver y hacer.

Capas de seguridad propias, encima de los permisos de Odoo:

- Tres niveles: lectura (siempre), escritura (``ODOO_MCP_WRITE``; apagada por
  defecto en producción) y administración (``ODOO_MCP_ADMIN``: modelos de
  seguridad/configuración como usuarios, grupos, parámetros, crons, módulos).
- Borrado físico (``unlink``) bloqueado salvo ``ODOO_MCP_ALLOW_DELETE=1``:
  se archiva en su lugar.
- Lista blanca opcional de modelos (``ODOO_MCP_MODELS``, admite ``sale.*``).
- Registro de auditoría JSONL de cada operación de escritura (o intento).

Solo biblioteca estándar. Configuración por variables de entorno; ver
erp/mcp/README.md.
"""

from __future__ import annotations

import datetime as _dt
import fnmatch
import json
import os
import pathlib
import sys
import urllib.error
import urllib.request
from typing import Any

SERVER_NAME = "odoo"
SERVER_VERSION = "1.0.0"
SUPPORTED_PROTOCOLS = ("2025-06-18", "2025-03-26", "2024-11-05")

MAX_LIMIT = 500
DEFAULT_LIMIT = 50
MAX_WRITE_IDS = 200
MAX_TEXT = 4000  # caracteres por valor de texto en los resultados
MAX_RESPONSE = 120_000  # caracteres por respuesta de herramienta

# Métodos que no modifican datos: se permiten en modo solo lectura.
READ_METHODS = frozenset(
    {
        "read",
        "search",
        "search_read",
        "search_count",
        "name_search",
        "fields_get",
        "default_get",
        "formatted_read_group",
        "read_group",
        "web_search_read",
        "web_read",
        "get_views",
        "context_get",
        "check_access",
        "has_group",
        "get_formview_id",
    }
)

# Modelos de seguridad y configuración: escribir en ellos exige nivel admin.
PROTECTED_MODELS = frozenset(
    {
        "res.users",
        "res.groups",
        "res.company",
        "res.users.apikeys",
        "ir.config_parameter",
        "ir.model.access",
        "ir.rule",
        "ir.module.module",
        "ir.cron",
        "ir.actions.server",
        "base.automation",
        "ir.mail_server",
        "fetchmail.server",
        "ir.model",
        "ir.model.fields",
        "ir.ui.view",
        "ir.attachment",
        "res.config.settings",
        "base.module.upgrade",
        "base.module.uninstall",
    }
)

# Nunca, ni con admin: credenciales y llaves.
FORBIDDEN_MODELS = frozenset({"res.users.apikeys", "res.users.apikeys.description", "auth.totp.device"})


class ConfigError(Exception):
    pass


class OdooError(Exception):
    pass


class Policy:
    """Decide qué se permite según el entorno y las variables ODOO_MCP_*."""

    def __init__(self, env: dict[str, str] | None = None):
        e = os.environ if env is None else env
        self.env_name = (e.get("ODOO_ENV") or "dev").strip().lower()
        prod = self.env_name in ("prod", "production", "produccion", "producción")
        self.is_prod = prod

        def flag(name: str, default: bool) -> bool:
            value = (e.get(name) or "").strip().lower()
            if value in ("1", "true", "yes", "on", "si", "sí"):
                return True
            if value in ("0", "false", "no", "off"):
                return False
            return default

        self.write = flag("ODOO_MCP_WRITE", not prod)
        self.admin = flag("ODOO_MCP_ADMIN", False) and self.write
        self.delete = flag("ODOO_MCP_ALLOW_DELETE", False) and self.write
        raw = (e.get("ODOO_MCP_MODELS") or "").strip()
        self.models = [m.strip() for m in raw.split(",") if m.strip()]

    def describe(self) -> dict[str, Any]:
        return {
            "entorno": self.env_name,
            "escritura": self.write,
            "administracion": self.admin,
            "borrado_fisico": self.delete,
            "modelos_permitidos": self.models or "todos (según permisos del usuario de Odoo)",
        }

    def model_allowed(self, model: str) -> bool:
        if model in FORBIDDEN_MODELS:
            return False
        if not self.models:
            return True
        return any(fnmatch.fnmatchcase(model, pattern) for pattern in self.models)

    def check(self, model: str, method: str) -> None:
        """Lanza PermissionError si la operación no está permitida."""
        if not isinstance(model, str) or not model or not isinstance(method, str) or not method:
            raise PermissionError("Modelo y método son obligatorios")
        if method.startswith("_"):
            raise PermissionError("Los métodos privados (_...) no se pueden llamar")
        if not self.model_allowed(model):
            raise PermissionError(f"El modelo {model} no está permitido para este servidor (ODOO_MCP_MODELS)")
        if method in READ_METHODS:
            return
        if not self.write:
            raise PermissionError(
                f"Modo solo lectura en '{self.env_name}': {model}.{method} modifica datos. "
                "Para permitirlo, quien administra el servidor MCP debe poner ODOO_MCP_WRITE=1."
            )
        if method == "unlink" and not self.delete:
            raise PermissionError(
                "Borrado físico bloqueado. Archiva el registro (método action_archive) "
                "o habilita ODOO_MCP_ALLOW_DELETE=1 de forma explícita."
            )
        if model in PROTECTED_MODELS and not self.admin:
            raise PermissionError(
                f"{model} es un modelo de seguridad/configuración: requiere ODOO_MCP_ADMIN=1 "
                "(úsalo solo con el agente de administración)."
            )


class OdooClient:
    def __init__(self, url: str, db: str, api_key: str, timeout: float = 60.0):
        self.url = url.rstrip("/")
        self.db = db
        self.api_key = api_key
        self.timeout = timeout

    @classmethod
    def from_env(cls) -> OdooClient:
        url = os.environ.get("ODOO_URL", "").strip()
        db = os.environ.get("ODOO_DB", "").strip()
        key = os.environ.get("ODOO_API_KEY", "").strip()
        missing = [n for n, v in (("ODOO_URL", url), ("ODOO_DB", db), ("ODOO_API_KEY", key)) if not v]
        if missing:
            raise ConfigError(
                "Faltan variables de entorno para conectar con Odoo: "
                + ", ".join(missing)
                + ". Ver erp/mcp/README.md (sección Configuración)."
            )
        return cls(url, db, key)

    def call(self, model: str, method: str, ids: list[int] | None = None, context=None, **kwargs) -> Any:
        body: dict[str, Any] = dict(kwargs)
        if ids:
            body["ids"] = ids
        if context:
            body["context"] = context
        req = urllib.request.Request(
            f"{self.url}/json/2/{model}/{method}",
            data=json.dumps(body).encode(),
            method="POST",
            headers={
                "Content-Type": "application/json; charset=utf-8",
                "Authorization": f"bearer {self.api_key}",
                "X-Odoo-Database": self.db,
                "User-Agent": f"odoo-mcp/{SERVER_VERSION}",
            },
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                raw = resp.read()
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "replace")
            try:
                data = json.loads(detail)
                message = data.get("message") or data.get("name") or detail
                name = data.get("name", "")
            except ValueError:
                message, name = detail[:500], ""
            if exc.code == 401:
                message = "API key inválida o caducada (401). " + message
            raise OdooError(f"HTTP {exc.code} {name}: {message}".strip()) from None
        except urllib.error.URLError as exc:
            raise OdooError(f"No se pudo conectar con {self.url}: {exc.reason}") from None
        return json.loads(raw) if raw else None


class AuditLog:
    def __init__(self, path: str | None, env_name: str):
        if path is None:
            base = os.environ.get("XDG_STATE_HOME") or os.path.join(os.path.expanduser("~"), ".local", "state")
            path = os.path.join(base, "odoo-mcp", f"audit-{env_name}.jsonl")
        self.path = pathlib.Path(path)

    def write(self, entry: dict[str, Any]) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            entry = {"ts": _dt.datetime.now(_dt.UTC).isoformat(timespec="seconds"), **entry}
            fd = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
            with os.fdopen(fd, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(entry, ensure_ascii=False, default=str) + "\n")
        except OSError as exc:  # la auditoría nunca debe tumbar la operación
            print(f"[odoo-mcp] no se pudo escribir la auditoría: {exc}", file=sys.stderr)


def _trim(value: Any) -> Any:
    if isinstance(value, str) and len(value) > MAX_TEXT:
        return value[:MAX_TEXT] + f"… [{len(value) - MAX_TEXT} caracteres omitidos]"
    if isinstance(value, list):
        return [_trim(v) for v in value]
    if isinstance(value, dict):
        return {k: _trim(v) for k, v in value.items()}
    return value


def _as_list(value: Any, name: str) -> list:
    if value is None:
        return []
    if not isinstance(value, list):
        raise ValueError(f"'{name}' debe ser una lista")
    return value


def _ids(value: Any) -> list[int]:
    ids = _as_list(value, "ids")
    if not all(isinstance(i, int) and not isinstance(i, bool) for i in ids):
        raise ValueError("'ids' debe ser una lista de enteros")
    return ids


# --------------------------------------------------------------------------- herramientas

CONTEXT_SCHEMA = {
    "type": "object",
    "description": 'Contexto de Odoo opcional, p. ej. {"lang": "es_MX", "active_test": false}',
}

TOOLS: list[dict[str, Any]] = [
    {
        "name": "context",
        "description": (
            "Primera llamada recomendada. Devuelve entorno (dev/test/prod), base de datos, usuario de Odoo con el "
            "que se opera, idioma/zona horaria, política de permisos de este servidor (lectura/escritura/admin) y "
            "aplicaciones instaladas."
        ),
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
        "annotations": {"readOnlyHint": True, "openWorldHint": False},
    },
    {
        "name": "list_models",
        "description": (
            "Busca modelos de Odoo por nombre técnico o descripción. Las descripciones suelen estar en inglés: "
            "busca 'invoice', 'sale' o 'stock' mejor que 'factura'."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {"search": {"type": "string"}, "limit": {"type": "integer", "default": 30}},
            "required": ["search"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True, "openWorldHint": False},
    },
    {
        "name": "fields",
        "description": (
            "Describe los campos de un modelo (tipo, etiqueta, obligatorio, solo lectura, relación, opciones de "
            "selección). Úsalo antes de crear o escribir para no adivinar nombres de campos."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "model": {"type": "string"},
                "fields": {"type": "array", "items": {"type": "string"}, "description": "Filtrar a estos campos"},
                "required_only": {"type": "boolean", "default": False},
            },
            "required": ["model"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True, "openWorldHint": False},
    },
    {
        "name": "search_read",
        "description": (
            "Busca registros con un dominio de Odoo y devuelve los campos pedidos, más el total que cumple el "
            'dominio. Ejemplo de dominio: [["state","=","sale"],["amount_total",">",1000]]. Pide solo los '
            "campos necesarios."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "model": {"type": "string"},
                "domain": {"type": "array", "default": []},
                "fields": {"type": "array", "items": {"type": "string"}},
                "limit": {"type": "integer", "default": DEFAULT_LIMIT, "maximum": MAX_LIMIT},
                "offset": {"type": "integer", "default": 0},
                "order": {"type": "string", "description": "p. ej. 'date_order desc'"},
                "context": CONTEXT_SCHEMA,
            },
            "required": ["model", "fields"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True, "openWorldHint": False},
    },
    {
        "name": "read_group",
        "description": (
            "Agrega datos para reportes (como una tabla dinámica). groupby admite granularidad de fecha "
            "('date_order:month'); aggregates usa 'campo:sum|avg|min|max|count_distinct' o '__count'."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "model": {"type": "string"},
                "domain": {"type": "array", "default": []},
                "groupby": {"type": "array", "items": {"type": "string"}},
                "aggregates": {"type": "array", "items": {"type": "string"}, "default": ["__count"]},
                "order": {"type": "string"},
                "limit": {"type": "integer"},
                "context": CONTEXT_SCHEMA,
            },
            "required": ["model", "groupby"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True, "openWorldHint": False},
    },
    {
        "name": "create",
        "description": (
            "Crea uno o varios registros. MODIFICA DATOS: llámalo solo después de mostrar al usuario lo que se va a "
            "crear y obtener su confirmación. Relaciones x2many con comandos de Odoo, p. ej. "
            'order_line: [[0, 0, {"product_id": 5, "product_uom_qty": 2}]].'
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "model": {"type": "string"},
                "values": {
                    "oneOf": [{"type": "object"}, {"type": "array", "items": {"type": "object"}}],
                    "description": "Diccionario de valores o lista de diccionarios",
                },
                "context": CONTEXT_SCHEMA,
            },
            "required": ["model", "values"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": False, "destructiveHint": False, "openWorldHint": False},
    },
    {
        "name": "write",
        "description": (
            "Actualiza campos de registros existentes. MODIFICA DATOS: muestra antes el cambio (valor actual → "
            f"nuevo) y pide confirmación. Máximo {MAX_WRITE_IDS} registros por llamada."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "model": {"type": "string"},
                "ids": {"type": "array", "items": {"type": "integer"}},
                "values": {"type": "object"},
                "context": CONTEXT_SCHEMA,
            },
            "required": ["model", "ids", "values"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": False, "destructiveHint": True, "idempotentHint": True, "openWorldHint": False},
    },
    {
        "name": "call",
        "description": (
            "Ejecuta un método público de negocio, p. ej. sale.order.action_confirm, account.move.action_post, "
            "stock.picking.button_validate, crm.lead.action_set_won, action_archive, message_post, "
            "activity_schedule. Si el método modifica datos, pide confirmación al usuario antes. Si devuelve una "
            "acción de ventana (asistente), explícalo al usuario: puede requerir pasos adicionales."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "model": {"type": "string"},
                "method": {"type": "string"},
                "ids": {"type": "array", "items": {"type": "integer"}, "default": []},
                "kwargs": {"type": "object", "default": {}, "description": "Argumentos con nombre del método"},
                "context": CONTEXT_SCHEMA,
            },
            "required": ["model", "method"],
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": False, "destructiveHint": True, "openWorldHint": False},
    },
]


class OdooMCP:
    def __init__(self, client: OdooClient | None = None, policy: Policy | None = None, audit: AuditLog | None = None):
        self.policy = policy or Policy()
        self._client = client
        self.audit = audit or AuditLog(os.environ.get("ODOO_MCP_AUDIT_LOG") or None, self.policy.env_name)

    @property
    def client(self) -> OdooClient:
        if self._client is None:
            self._client = OdooClient.from_env()
        return self._client

    # -- ejecución con política y auditoría
    def _run(self, model: str, method: str, ids=None, context=None, **kwargs) -> Any:
        self.policy.check(model, method)
        is_write = method not in READ_METHODS
        try:
            result = self.client.call(model, method, ids=ids, context=context, **kwargs)
        except Exception as exc:
            if is_write:
                self.audit.write(
                    {
                        "env": self.policy.env_name,
                        "model": model,
                        "method": method,
                        "ids": ids,
                        "args": kwargs,
                        "ok": False,
                        "error": str(exc),
                    }
                )
            raise
        if is_write:
            self.audit.write(
                {
                    "env": self.policy.env_name,
                    "model": model,
                    "method": method,
                    "ids": ids,
                    "args": kwargs,
                    "ok": True,
                    "result": result if isinstance(result, (int, list, bool)) else "…",
                }
            )
        return result

    # -- herramientas
    def tool_context(self, _args: dict) -> dict:
        ctx = self._run("res.users", "context_get")
        uid = ctx.get("uid")
        user = {}
        if uid:
            rows = self._run(
                "res.users",
                "search_read",
                domain=[["id", "=", uid]],
                fields=["name", "login", "company_id", "company_ids"],
            )
            user = rows[0] if rows else {}
        apps = self._run(
            "ir.module.module",
            "search_read",
            domain=[["state", "=", "installed"], ["application", "=", True]],
            fields=["name", "shortdesc"],
            order="shortdesc",
        )
        return {
            "url": self.client.url,
            "base_de_datos": self.client.db,
            "usuario": user,
            "idioma": ctx.get("lang"),
            "zona_horaria": ctx.get("tz"),
            "politica": self.policy.describe(),
            "aplicaciones_instaladas": [
                f"{a.get('shortdesc') or a.get('display_name')} ({a.get('name', '?')})" for a in apps
            ],
        }

    def tool_list_models(self, args: dict) -> list:
        term = str(args.get("search", ""))
        limit = min(int(args.get("limit") or 30), 100)
        rows = self._run(
            "ir.model",
            "search_read",
            domain=["|", ["model", "ilike", term], ["name", "ilike", term]],
            fields=["model", "name"],
            limit=limit,
            order="model",
        )
        return [r for r in rows if self.policy.model_allowed(r["model"])]

    def tool_fields(self, args: dict) -> dict:
        model = args["model"]
        attrs = ["string", "type", "required", "readonly", "relation", "selection", "help", "store"]
        kwargs: dict[str, Any] = {"attributes": attrs}
        if args.get("fields"):
            kwargs["allfields"] = _as_list(args["fields"], "fields")
        data = self._run(model, "fields_get", **kwargs)
        if args.get("required_only"):
            data = {k: v for k, v in data.items() if v.get("required") and not v.get("readonly")}
        return data

    def tool_search_read(self, args: dict) -> dict:
        model = args["model"]
        domain = _as_list(args.get("domain"), "domain")
        fields = _as_list(args.get("fields"), "fields") or ["display_name"]
        limit = max(1, min(int(args.get("limit") or DEFAULT_LIMIT), MAX_LIMIT))
        offset = max(0, int(args.get("offset") or 0))
        ctx = args.get("context") or None
        kwargs: dict[str, Any] = {"domain": domain, "fields": fields, "limit": limit, "offset": offset}
        if args.get("order"):
            kwargs["order"] = args["order"]
        rows = self._run(model, "search_read", context=ctx, **kwargs)
        total = self._run(model, "search_count", context=ctx, domain=domain)
        return {"total": total, "devueltos": len(rows), "offset": offset, "registros": rows}

    def tool_read_group(self, args: dict) -> list:
        kwargs: dict[str, Any] = {
            "domain": _as_list(args.get("domain"), "domain"),
            "groupby": _as_list(args.get("groupby"), "groupby"),
            "aggregates": _as_list(args.get("aggregates"), "aggregates") or ["__count"],
        }
        if args.get("order"):
            kwargs["order"] = args["order"]
        if args.get("limit"):
            kwargs["limit"] = int(args["limit"])
        groups = self._run(args["model"], "formatted_read_group", context=args.get("context") or None, **kwargs)
        for group in groups or []:
            group.pop("__extra_domain", None)  # ruido interno del cliente web
        return groups

    def tool_create(self, args: dict) -> dict:
        values = args.get("values")
        vals_list = values if isinstance(values, list) else [values]
        if not vals_list or not all(isinstance(v, dict) for v in vals_list):
            raise ValueError("'values' debe ser un diccionario o una lista de diccionarios")
        ids = self._run(args["model"], "create", context=args.get("context") or None, vals_list=vals_list)
        return {"creados": ids}

    def tool_write(self, args: dict) -> dict:
        ids = _ids(args.get("ids"))
        if not ids:
            raise ValueError("'ids' no puede estar vacío")
        if len(ids) > MAX_WRITE_IDS:
            raise ValueError(f"Máximo {MAX_WRITE_IDS} registros por llamada; divide la operación")
        if not isinstance(args.get("values"), dict) or not args["values"]:
            raise ValueError("'values' debe ser un diccionario no vacío")
        ok = self._run(args["model"], "write", ids=ids, context=args.get("context") or None, vals=args["values"])
        return {"actualizados": ids if ok else [], "ok": bool(ok)}

    def tool_call(self, args: dict) -> Any:
        ids = _ids(args.get("ids"))
        if len(ids) > MAX_WRITE_IDS:
            raise ValueError(f"Máximo {MAX_WRITE_IDS} registros por llamada")
        kwargs = args.get("kwargs") or {}
        if not isinstance(kwargs, dict):
            raise ValueError("'kwargs' debe ser un objeto")
        result = self._run(args["model"], args["method"], ids=ids, context=args.get("context") or None, **kwargs)
        if isinstance(result, dict) and str(result.get("type", "")).startswith("ir.actions"):
            return {
                "aviso": (
                    "Odoo devolvió una acción de ventana. Si res_model es el registro resultante (p. ej. "
                    "account.payment, account.move) la operación terminó; si es un asistente (wizard, confirmation, "
                    "departure...) falta un paso: complétalo o explícaselo al usuario."
                ),
                "accion": {k: result.get(k) for k in ("type", "name", "res_model", "res_id", "context", "view_mode")},
            }
        return result

    # -- MCP
    def handle(self, msg: dict) -> dict | None:
        method = msg.get("method")
        mid = msg.get("id")
        if mid is None:  # notificación
            return None
        if method == "initialize":
            requested = (msg.get("params") or {}).get("protocolVersion")
            version = requested if requested in SUPPORTED_PROTOCOLS else SUPPORTED_PROTOCOLS[0]
            return self._ok(
                mid,
                {
                    "protocolVersion": version,
                    "capabilities": {"tools": {"listChanged": False}},
                    "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
                    "instructions": (
                        "Opera Odoo con los permisos del usuario dueño de la API key. Llama primero a 'context'. "
                        "Antes de create/write/call que modifiquen datos, muestra el plan al usuario y espera su "
                        "confirmación. Nunca borres: archiva."
                    ),
                },
            )
        if method == "ping":
            return self._ok(mid, {})
        if method == "tools/list":
            return self._ok(mid, {"tools": TOOLS})
        if method == "tools/call":
            params = msg.get("params") or {}
            name = params.get("name")
            args = params.get("arguments") or {}
            handler = getattr(self, f"tool_{name}", None)
            if handler is None or name not in {t["name"] for t in TOOLS}:
                return self._err(mid, -32602, f"Herramienta desconocida: {name}")
            try:
                result = handler(args)
                text = json.dumps(_trim(result), ensure_ascii=False, indent=1, default=str)
                if len(text) > MAX_RESPONSE:
                    text = text[:MAX_RESPONSE] + "\n… [respuesta truncada: usa limit/offset o menos campos]"
                return self._ok(mid, {"content": [{"type": "text", "text": text}], "isError": False})
            except (PermissionError, ConfigError, OdooError, ValueError, KeyError, TypeError) as exc:
                kind = {PermissionError: "Bloqueado por política", ConfigError: "Configuración", OdooError: "Odoo"}.get(
                    type(exc), "Argumentos inválidos"
                )
                return self._ok(mid, {"content": [{"type": "text", "text": f"{kind}: {exc}"}], "isError": True})
        return self._err(mid, -32601, f"Método no soportado: {method}")

    @staticmethod
    def _ok(mid, result):
        return {"jsonrpc": "2.0", "id": mid, "result": result}

    @staticmethod
    def _err(mid, code, message):
        return {"jsonrpc": "2.0", "id": mid, "error": {"code": code, "message": message}}


def main() -> None:
    server = OdooMCP()
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            reply = OdooMCP._err(None, -32700, "JSON inválido")
        else:
            reply = server.handle(msg) if isinstance(msg, dict) else OdooMCP._err(None, -32600, "Petición inválida")
        if reply is not None:
            sys.stdout.write(json.dumps(reply, ensure_ascii=False) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
