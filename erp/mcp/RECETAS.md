# Recetas de operación de Odoo 19 vía MCP

Recetas para los agentes funcionales (`.claude/agents/odoo-*.md`). Las marcadas
✅ se ejecutaron contra Odoo 19.0 Community (`erp/`) a través de este
servidor MCP. Las marcadas ⚠️ no están probadas: verifícalas primero con
`fields` y en desarrollo. Herramientas: `context`, `list_models`, `fields`,
`search_read`, `read_group`, `create`, `write`, `call`.

Reglas generales:

- Antes de crear/escribir, consulta los campos con `fields` (obligatorios y
  opciones de selección). No adivines nombres: en Odoo 19 los grupos del usuario
  son `group_ids`, las vistas de lista `list`, etc.
- Relaciones x2many con comandos: `[0, 0, {valores}]` crear línea,
  `[1, id, {valores}]` actualizar, `[4, id]` vincular, `[3, id]` desvincular,
  `[6, 0, [ids]]` reemplazar.
- Los asistentes (wizards) se operan creando el registro del asistente con
  `context` = `{"active_model": ..., "active_ids": [...]}` y llamando su método
  con el mismo `context`.
- Si `call` devuelve una acción de ventana (`aviso: ... asistente`), el proceso
  no terminó: identifica el asistente (`res_model`) y complétalo o explica al usuario.
- Nunca se borra: `action_archive` / `action_unarchive`.

## CRM

| Operación | Llamada | |
|---|---|---|
| Embudo por etapa | `read_group` `crm.lead` groupby `["stage_id"]`, aggregates `["__count","expected_revenue:sum"]` | ✅ |
| Embudo por canal de origen | igual con groupby `["lead_channel"]` | ✅ |
| Crear oportunidad | `create` `crm.lead` `{name, partner_id, lead_channel, expected_revenue, user_id?, type:"opportunity"}` | ✅ |
| Programar actividad | `call` `crm.lead.activity_schedule` ids `[id]` kwargs `{"act_type_xmlid":"mail.mail_activity_data_call","summary":"…","date_deadline":"AAAA-MM-DD","user_id":N}` (tipos: `mail_activity_data_call`, `_email`, `_meeting`, `_todo`) | ✅ |
| Nota interna en el historial | `call` `<modelo>.message_post` kwargs `{"body":"…","message_type":"comment","subtype_xmlid":"mail.mt_note"}` (cualquier modelo con chatter) | ✅ |
| Ganar | `call` `crm.lead.action_set_won` | ✅ |
| Perder | `call` `crm.lead.action_set_lost` kwargs `{"lost_reason_id": N}` (motivos en `crm.lost.reason`) | ✅ |
| Archivar | `call` `crm.lead.action_archive` | ✅ |

## Ventas (pedido → entrega → factura → cobro) ✅

1. Cliente y producto: `search_read` `res.partner` / `product.product` (`sale_ok = True`).
2. Cotización: `create` `sale.order` `{partner_id, order_line: [[0,0,{product_id, product_uom_qty, price_unit?, discount?}]]}`.
3. Confirmar: `call` `sale.order.action_confirm` ids `[so]` → `true`.
4. Entregar (si la política de facturación es "cantidades entregadas"):
   `search_read` `stock.picking` dominio `[["sale_id","=",so]]` →
   `call` `stock.picking.button_validate` ids `[picking]` context `{"skip_sms": true}`.
5. Facturar: `create` `sale.advance.payment.inv` `{"advance_payment_method":"delivered"}`
   context `{"active_model":"sale.order","active_ids":[so],"active_id":so}` →
   `call` `sale.advance.payment.inv.create_invoices` ids `[wizard]` con el mismo context.
   La factura queda en borrador: `search_read` `account.move` `[["invoice_origin","=","S000NN"]]`.

Otros: enviar cotización por correo ⚠️ (`action_quotation_send` abre un asistente de
correo: mejor `message_post` con el PDF o pedir al usuario que lo envíe desde Odoo);
cancelar ⚠️ `sale.order.action_cancel` (puede abrir asistente).

## Contabilidad / Facturación

| Operación | Llamada | |
|---|---|---|
| Publicar factura | `call` `account.move.action_post` ids `[inv]` (devuelve `false`: es normal) | ✅ |
| Registrar cobro/pago total | `create` `account.payment.register` `{}` context `{"active_model":"account.move","active_ids":[inv]}` → `call` `action_create_payments` mismo context | ✅ |
| Pago parcial / fecha / diario | en el `create` del asistente: `{"amount": X, "payment_date":"AAAA-MM-DD", "journal_id": N}` → `payment_state` queda `partial` | ✅ |
| Cartera por cliente | `read_group` `account.move.line` dominio `[["account_type","=","asset_receivable"],["parent_state","=","posted"],["amount_residual","!=",0]]` groupby `["partner_id"]` aggregates `["amount_residual:sum"]` | ✅ |
| Facturas vencidas | `search_read` `account.move` `[["move_type","=","out_invoice"],["state","=","posted"],["payment_state","in",["not_paid","partial"]],["invoice_date_due","<","AAAA-MM-DD"]]` (hoy) | ✅ |
| Cuentas por pagar | igual con `account_type = liability_payable` / `move_type = in_invoice` | ⚠️ |
| Nota de crédito | `create` `account.move.reversal` `{"reason":"…","journal_id": <diario de la factura>}` context `{"active_model":"account.move","active_ids":[inv]}` → `call` `refund_moves` (la nota queda en borrador: publícala con `action_post`) | ✅ |
| Volver a borrador | `call` `account.move.button_draft` (solo si el periodo no está bloqueado) | ⚠️ |

## Compras ✅

1. `create` `purchase.order` `{partner_id, order_line: [[0,0,{product_id, product_qty, price_unit?}]]}` (solicitud de cotización).
2. Confirmar: `call` `purchase.order.button_confirm` → `true`.
3. Recepción: `stock.picking` con `[["purchase_id","=",po]]` → `button_validate` (context `skip_sms`).
4. Factura de proveedor: `call` `purchase.order.action_create_invoice` (devuelve la acción de la factura borrador).

## Inventario

| Operación | Llamada | |
|---|---|---|
| Existencias por producto | `read_group` `stock.quant` `[["location_id.usage","=","internal"]]` groupby `["product_id"]` aggregates `["quantity:sum"]` | ✅ |
| Validar transferencia | `call` `stock.picking.button_validate` context `{"skip_sms": true}`; si devuelve el asistente `stock.backorder.confirmation`, pregunta al usuario si crear entrega parcial pendiente | ✅ |
| Transferencias atrasadas | `search_read` `stock.picking` `[["state","in",["assigned","confirmed","waiting"]],["scheduled_date","<","AAAA-MM-DD HH:MM:SS"]]` (UTC) | ✅ |
| Reglas de reabastecimiento | `stock.warehouse.orderpoint` (`product_min_qty`, `product_max_qty`) | ✅ |
| Ajuste de inventario | `write` `stock.quant` `{"inventory_quantity": X}` → `call` `action_apply_inventory` | ✅ |

## Proyectos

| Operación | Llamada | |
|---|---|---|
| Crear tarea | `create` `project.task` `{name, project_id, user_ids:[[6,0,[uid]]], date_deadline?, description?}` | ✅ |
| Mover de etapa | `write` `project.task` `{"stage_id": N}` (etapas del proyecto: `project.task.type` con `[["project_ids","in",[proyecto]]]`) | ✅ |
| Carga por persona | `read_group` `project.task` `[["state","not in",["1_done","1_canceled"]]]` groupby `["user_ids"]` | ✅ |

## Empleados (RR. HH.)

| Operación | Llamada | |
|---|---|---|
| Directorio | `search_read` `hr.employee` `["name","job_title","department_id","parent_id","work_email"]` | ✅ |
| Organigrama | `read_group` `hr.employee` groupby `["department_id"]` | ✅ |
| Alta | `create` `hr.employee` `{name, job_title, department_id, parent_id, work_email}` | ✅ |
| Baja | `call` `hr.employee.action_archive` devuelve el asistente `hr.departure.wizard` (motivo y fecha de salida): pide esos datos y complétalo, o indica hacerlo en Odoo | ✅ |

## Administración (servidor `odoo-admin`)

| Operación | Llamada | |
|---|---|---|
| Usuarios | `search_read` `res.users` `["name","login","group_ids","share","active","login_date"]` | ✅ |
| Crear usuario interno | `create` `res.users` `{name, login, email, group_ids: [[6,0,[ids]]]}` (grupos: `search_read` `res.groups` campo `full_name`, p. ej. "Sales / User: Own Documents Only") | ✅ |
| Desactivar usuario | `call` `res.users.action_archive` | ✅ |
| Módulos instalados | `search_read` `ir.module.module` `[["state","=","installed"]]` | ✅ |
| Tareas programadas | `search_read` `ir.cron` `["name","active","nextcall","interval_number","interval_type"]` | ✅ |
