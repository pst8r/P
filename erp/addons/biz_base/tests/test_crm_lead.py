from odoo.tests import TransactionCase, tagged


@tagged("post_install", "-at_install", "biz_base")
class TestCrmLeadChannel(TransactionCase):
    def test_channel_is_stored_and_searchable(self):
        lead = self.env["crm.lead"].create({"name": "Prospecto de prueba", "lead_channel": "referral"})
        found = self.env["crm.lead"].search([("lead_channel", "=", "referral"), ("id", "=", lead.id)])
        self.assertEqual(found, lead)

    def test_channel_is_in_views(self):
        lead_model = self.env["crm.lead"]
        for view_type in ("form", "list", "search"):
            arch = lead_model.get_view(view_type=view_type)["arch"]
            self.assertIn('name="lead_channel"', arch, f"Falta lead_channel en la vista {view_type}")

    def test_core_apps_installed(self):
        modules = self.env["ir.module.module"].search(
            [("name", "in", ["crm", "sale_management", "account", "purchase", "stock", "project", "hr"])]
        )
        self.assertEqual(set(modules.mapped("state")), {"installed"})
