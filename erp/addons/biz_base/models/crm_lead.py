from odoo import fields, models


class CrmLead(models.Model):
    _inherit = "crm.lead"

    lead_channel = fields.Selection(
        selection=[
            ("web", "Sitio web"),
            ("referral", "Referido"),
            ("social", "Redes sociales"),
            ("call", "Llamada"),
            ("event", "Evento"),
            ("other", "Otro"),
        ],
        string="Canal de origen",
        tracking=True,
        index=True,
        help="Por dónde llegó el prospecto. Sirve para medir qué canal genera más ventas.",
    )
