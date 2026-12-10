{
    "name": "Base del negocio",
    "summary": "Instala y configura las apps del CRM/ERP de la empresa",
    "description": """
Módulo raíz del ERP. Sus dependencias definen qué aplicaciones de Odoo usa el
negocio (CRM, Ventas, Facturación, Compras, Inventario, Proyectos, Empleados)
y aquí viven las personalizaciones propias. Instalar este módulo deja el
sistema listo; actualizarlo aplica los cambios de cada versión.
""",
    "version": "19.0.1.0.0",
    "category": "Hidden",
    "author": "P",
    "license": "LGPL-3",
    "depends": [
        "contacts",
        "calendar",
        "crm",
        "sale_management",
        "account",
        "purchase",
        "stock",
        "project",
        "hr",
    ],
    "data": [
        "views/crm_lead_views.xml",
    ],
    "installable": True,
    "application": False,
}
