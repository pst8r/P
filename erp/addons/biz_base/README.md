# biz_base — Base del negocio

Módulo raíz del ERP: sus dependencias (`__manifest__.py`) definen las apps
instaladas y aquí van las personalizaciones propias.

- `crm.lead.lead_channel`: canal de origen del prospecto (formulario, lista,
  búsqueda y agrupación).

Pruebas: `docker compose ... run --rm odoo odoo -d test -i biz_base --test-tags /biz_base --stop-after-init`
