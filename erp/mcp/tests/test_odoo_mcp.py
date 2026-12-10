"""Pruebas del servidor MCP contra un Odoo simulado (sin red ni Docker).

python3 -m unittest discover -s erp/mcp/tests -v
"""

import json
import os
import pathlib
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

import odoo_mcp  # noqa: E402


class FakeOdoo(BaseHTTPRequestHandler):
    calls: list = []

    def log_message(self, *args):
        pass

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        _, _, _, model, method = self.path.split("/")
        FakeOdoo.calls.append((model, method, body, dict(self.headers)))
        if self.headers.get("Authorization") != "bearer good-key":
            return self._send(401, {"name": "AccessDenied", "message": "Invalid apikey"})
        if model == "res.users" and method == "context_get":
            return self._send(200, {"uid": 7, "lang": "es_MX", "tz": "America/Mexico_City"})
        if method == "search_read":
            return self._send(200, [{"id": 1, "display_name": "Prueba", "notes": "x" * 5000}])
        if method == "search_count":
            return self._send(200, 1)
        if method == "create":
            return self._send(200, list(range(10, 10 + len(body["vals_list"]))))
        if method == "write":
            return self._send(200, True)
        if method == "action_confirm":
            return self._send(200, {"type": "ir.actions.act_window", "res_model": "x.wizard", "name": "Asistente"})
        if method == "boom":
            return self._send(422, {"name": "odoo.exceptions.UserError", "message": "No se puede confirmar"})
        return self._send(200, None)

    def _send(self, code, payload):
        data = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.httpd = HTTPServer(("127.0.0.1", 0), FakeOdoo)
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls.httpd.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()

    def setUp(self):
        FakeOdoo.calls.clear()
        self.tmp = tempfile.TemporaryDirectory()
        self.audit_path = os.path.join(self.tmp.name, "audit.jsonl")

    def tearDown(self):
        self.tmp.cleanup()

    def server(self, key="good-key", **env):
        policy = odoo_mcp.Policy({"ODOO_ENV": "dev", **env})
        client = odoo_mcp.OdooClient(self.url, "erp_dev", key)
        return odoo_mcp.OdooMCP(client, policy, odoo_mcp.AuditLog(self.audit_path, policy.env_name))

    def tool(self, srv, name, **args):
        reply = srv.handle(
            {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": args}}
        )
        result = reply["result"]
        return result["isError"], result["content"][0]["text"]

    def audit(self):
        if not os.path.exists(self.audit_path):
            return []
        with open(self.audit_path) as fh:
            return [json.loads(line) for line in fh]


class TestProtocol(Base):
    def test_initialize_and_list(self):
        srv = self.server()
        init = srv.handle(
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}}
        )
        self.assertEqual(init["result"]["protocolVersion"], "2025-06-18")
        self.assertIsNone(srv.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}))
        tools = srv.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})["result"]["tools"]
        self.assertEqual(
            {t["name"] for t in tools},
            {"context", "list_models", "fields", "search_read", "read_group", "create", "write", "call"},
        )

    def test_unknown_method(self):
        reply = self.server().handle({"jsonrpc": "2.0", "id": 3, "method": "nope"})
        self.assertEqual(reply["error"]["code"], -32601)


class TestReads(Base):
    def test_context(self):
        err, text = self.tool(self.server(), "context")
        self.assertFalse(err, text)
        data = json.loads(text)
        self.assertEqual(data["idioma"], "es_MX")
        self.assertEqual(data["politica"]["entorno"], "dev")

    def test_search_read_trims_and_counts(self):
        err, text = self.tool(self.server(), "search_read", model="res.partner", fields=["display_name", "notes"])
        self.assertFalse(err, text)
        data = json.loads(text)
        self.assertEqual(data["total"], 1)
        self.assertIn("caracteres omitidos", data["registros"][0]["notes"])
        model, method, body, headers = FakeOdoo.calls[0]
        self.assertEqual((model, method), ("res.partner", "search_read"))
        self.assertEqual(headers["X-Odoo-Database"], "erp_dev")
        self.assertEqual(body["limit"], odoo_mcp.DEFAULT_LIMIT)

    def test_limit_capped(self):
        self.tool(self.server(), "search_read", model="res.partner", fields=["name"], limit=100000)
        self.assertEqual(FakeOdoo.calls[0][2]["limit"], odoo_mcp.MAX_LIMIT)

    def test_reads_allowed_in_prod_readonly(self):
        err, _ = self.tool(self.server(ODOO_ENV="prod"), "search_read", model="sale.order", fields=["name"])
        self.assertFalse(err)

    def test_bad_key(self):
        err, text = self.tool(self.server(key="bad"), "search_read", model="res.partner", fields=["name"])
        self.assertTrue(err)
        self.assertIn("401", text)


class TestPolicy(Base):
    def test_prod_is_readonly_by_default(self):
        err, text = self.tool(self.server(ODOO_ENV="prod"), "create", model="crm.lead", values={"name": "x"})
        self.assertTrue(err)
        self.assertIn("solo lectura", text)
        self.assertEqual(FakeOdoo.calls, [])

    def test_prod_write_when_enabled(self):
        err, text = self.tool(
            self.server(ODOO_ENV="prod", ODOO_MCP_WRITE="1"), "create", model="crm.lead", values={"name": "x"}
        )
        self.assertFalse(err, text)

    def test_unlink_blocked(self):
        err, text = self.tool(self.server(), "call", model="crm.lead", method="unlink", ids=[1])
        self.assertTrue(err)
        self.assertIn("action_archive", text)

    def test_protected_model_needs_admin(self):
        err, text = self.tool(self.server(), "write", model="res.users", ids=[2], values={"name": "x"})
        self.assertTrue(err)
        self.assertIn("ODOO_MCP_ADMIN", text)
        err, _ = self.tool(self.server(ODOO_MCP_ADMIN="1"), "write", model="res.users", ids=[2], values={"name": "x"})
        self.assertFalse(err)

    def test_apikeys_forbidden_even_for_admin(self):
        err, _ = self.tool(self.server(ODOO_MCP_ADMIN="1"), "search_read", model="res.users.apikeys", fields=["name"])
        self.assertTrue(err)

    def test_private_methods_blocked(self):
        err, _ = self.tool(self.server(), "call", model="res.partner", method="_compute_display_name", ids=[1])
        self.assertTrue(err)

    def test_model_allowlist(self):
        srv = self.server(ODOO_MCP_MODELS="sale.*,res.partner")
        self.assertFalse(self.tool(srv, "search_read", model="sale.order.line", fields=["name"])[0])
        self.assertTrue(self.tool(srv, "search_read", model="account.move", fields=["name"])[0])

    def test_write_limits(self):
        srv = self.server()
        err, _ = self.tool(srv, "write", model="res.partner", ids=list(range(500)), values={"name": "x"})
        self.assertTrue(err)
        err, _ = self.tool(srv, "write", model="res.partner", ids=[], values={"name": "x"})
        self.assertTrue(err)


class TestWritesAndAudit(Base):
    def test_create_list_and_audit(self):
        err, text = self.tool(self.server(), "create", model="crm.lead", values=[{"name": "a"}, {"name": "b"}])
        self.assertFalse(err, text)
        self.assertEqual(json.loads(text)["creados"], [10, 11])
        entry = self.audit()[-1]
        self.assertEqual((entry["model"], entry["method"], entry["ok"]), ("crm.lead", "create", True))

    def test_reads_not_audited(self):
        self.tool(self.server(), "search_read", model="res.partner", fields=["name"])
        self.assertEqual(self.audit(), [])

    def test_wizard_action_is_explained(self):
        err, text = self.tool(self.server(), "call", model="sale.order", method="action_confirm", ids=[3])
        self.assertFalse(err, text)
        self.assertIn("asistente", text)
        self.assertIn("x.wizard", text)

    def test_odoo_error_is_reported_and_audited(self):
        err, text = self.tool(self.server(), "call", model="sale.order", method="boom", ids=[3])
        self.assertTrue(err)
        self.assertIn("No se puede confirmar", text)
        self.assertFalse(self.audit()[-1]["ok"])

    def test_missing_config(self):
        policy = odoo_mcp.Policy({"ODOO_ENV": "dev"})
        srv = odoo_mcp.OdooMCP(None, policy, odoo_mcp.AuditLog(self.audit_path, "dev"))
        saved = {k: os.environ.pop(k, None) for k in ("ODOO_URL", "ODOO_DB", "ODOO_API_KEY")}
        try:
            err, text = self.tool(srv, "context")
        finally:
            os.environ.update({k: v for k, v in saved.items() if v})
        self.assertTrue(err)
        self.assertIn("ODOO_URL", text)


if __name__ == "__main__":
    unittest.main()
