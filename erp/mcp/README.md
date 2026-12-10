# Agentes funcionales de Odoo (servidor MCP)

Permite que agentes de Claude **administren y operen los módulos de Odoo**
(CRM, Ventas, Contabilidad, Inventario, Compras, Proyectos, Empleados,
Administración) conversando en lenguaje natural, con controles de seguridad.

```
Tú ──▶ Claude Code ──▶ agente odoo-ventas ──▶ servidor MCP "odoo" ──JSON-2 + API key──▶ Odoo
                        (reglas y recetas)     (política + auditoría)                    (permisos del usuario)
```

## Piezas

| Pieza | Archivo | Rol |
|---|---|---|
| Servidor MCP | `erp/mcp/odoo_mcp.py` | 8 herramientas (`context`, `list_models`, `fields`, `search_read`, `read_group`, `create`, `write`, `call`) sobre la API JSON-2 de Odoo 19. Solo biblioteca estándar de Python. |
| Registro en Claude Code | `.mcp.json` | Dos instancias: **`odoo`** (operación) y **`odoo-admin`** (administración, otra API key). |
| Agentes | `.claude/agents/odoo-*.md` | Uno por área, con reglas, recetas y límites propios. |
| Recetas probadas | `erp/mcp/RECETAS.md` | Cómo hacer cada operación en Odoo 19 (✅ probadas / ⚠️ por probar). |
| Permisos de Claude Code | `.claude/settings.json` | Las lecturas no piden permiso; **toda escritura pide tu aprobación**. |
| API keys | `erp/scripts/mcp-apikey.sh` | Genera la clave de un usuario de Odoo en un entorno. |

## Agentes

| Agente | Área | Escribe | Ejemplos |
|---|---|---|---|
| `odoo-crm` | Embudo, prospectos, actividades | Sí | "Registra este prospecto…", "¿qué oportunidades están estancadas?" |
| `odoo-ventas` | Cotizaciones, pedidos, entrega, facturar pedidos | Sí | "Cotiza 10 sillas a Acme", "factura lo entregado del S00012" |
| `odoo-contabilidad` | Facturas, cobros/pagos, notas de crédito, cartera | Sí | "Registra el pago de la INV/2026/00008", "¿quién me debe más de 60 días?" |
| `odoo-inventario` | Existencias, transferencias, ajustes, reabasto | Sí | "¿Cuánto hay de…?", "valida la entrega WH/OUT/00045" |
| `odoo-compras` | Solicitudes y órdenes de compra, recepciones | Sí | "Pide 50 unidades al proveedor…", "¿qué compras no han llegado?" |
| `odoo-proyectos` | Proyectos, tareas, carga de trabajo | Sí | "Crea estas tareas del acta…", "¿qué está vencido?" |
| `odoo-rrhh` | Empleados, departamentos, organigrama | Sí (datos personales protegidos) | "Da de alta a…", "organigrama de ventas" |
| `odoo-analista` | KPIs y reportes de todas las áreas | **No** | "¿Cómo vamos este mes vs. el anterior?" |
| `odoo-admin` | Usuarios, accesos, crons, módulos | Sí, vía `odoo-admin` | "Crea un usuario de ventas para…", "¿quién es administrador?" |

Se usan pidiéndolo en el chat de Claude Code en este repositorio ("usa
odoo-ventas para…") o dejando que Claude elija el agente.

## Seguridad: cinco capas

1. **Permisos de Odoo**: el servidor actúa como el usuario dueño de la API key.
   Crea **usuarios de integración** con el mínimo de grupos necesarios.
2. **Política del servidor MCP**:
   - Lectura siempre permitida.
   - Escritura: activa por defecto en `dev`/`test`, **desactivada en `prod`**
     salvo `ODOO_MCP_WRITE=1`.
   - Modelos de seguridad y configuración (`res.users`, `res.groups`,
     `ir.config_parameter`, `ir.cron`, `ir.module.module`…) solo con
     `ODOO_MCP_ADMIN=1` (instancia `odoo-admin`).
   - `unlink` bloqueado (se archiva); API keys y 2FA inaccesibles siempre;
     métodos privados (`_…`) bloqueados.
   - Lista blanca opcional de modelos: `ODOO_MCP_MODELS=sale.*,res.partner`.
   - Topes: 500 registros por lectura, 200 por escritura, textos y respuestas truncados.
3. **Claude Code**: cada `create`/`write`/`call` pide tu aprobación (no están en
   la lista `allow`). No las agregues a `allow` para producción.
4. **Agentes**: muestran un resumen y piden un "sí" explícito antes de cada
   cambio, verifican el resultado y no buscan rodeos ante un bloqueo.
5. **Auditoría**: cada escritura (o intento) queda en
   `~/.local/state/odoo-mcp/audit-<entorno>.jsonl` (o `ODOO_MCP_AUDIT_LOG`), y en
   Odoo en el historial del registro con el usuario de integración.

## Configuración

### 1. Usuarios de integración en Odoo (una vez por entorno)

| Usuario sugerido | Grupos | Para |
|---|---|---|
| `agente.operaciones` | Ventas: Usuario (todos los documentos), CRM, Facturación, Inventario: Usuario, Compras: Usuario, Proyecto: Usuario, Empleados: Oficial | instancia `odoo` |
| `agente.admin` | Administración: Ajustes | instancia `odoo-admin` (solo quien administra) |

En producción puedes separar aún más (un usuario por área con su
`ODOO_MCP_MODELS`) registrando instancias adicionales en `.mcp.json`.

### 2. API keys

En el servidor del entorno:

```bash
cd /opt/erp            # o erp/ en tu equipo
scripts/mcp-apikey.sh agente.operaciones 90     # imprime ODOO_API_KEY=...
scripts/mcp-apikey.sh agente.admin 30
```

O en Odoo: avatar → Preferencias → Seguridad de la cuenta → Nueva API key.
Las claves caducan: renuévalas y revoca las que no uses.

### 3. Variables de entorno (en tu equipo, nunca en git)

```bash
export ODOO_URL=https://erp-test.tu-dominio.com
export ODOO_DB=erp_test
export ODOO_ENV=test                 # dev | test | prod
export ODOO_API_KEY=...              # agente.operaciones
export ODOO_ADMIN_API_KEY=...        # agente.admin (opcional)
# export ODOO_MCP_WRITE=1            # solo si quieres escrituras en prod
# export ODOO_MCP_MODELS=sale.*,crm.*,res.partner
```

Sin variables, apunta a `http://localhost:8069` / `erp_dev`. Al abrir Claude
Code en el repositorio, aprueba los servidores MCP `odoo` y `odoo-admin` del
proyecto. Comprueba con `/mcp` y pide: "usa odoo-analista y dime el contexto".

Recomendación: trabaja en **pruebas** para operaciones nuevas; en producción
empieza en solo lectura (sin `ODOO_MCP_WRITE`) con `odoo-analista`.

## Pruebas

```bash
python3 -m unittest discover -s erp/mcp/tests -v    # política y protocolo (Odoo simulado, en CI)
```

Validado además contra Odoo 19 real (base de desarrollo con datos demo): ciclo
pedido → entrega → factura → publicación → cobro total y parcial, nota de
crédito, compra → factura de proveedor, actividades, ganar/perder, ajuste de
inventario, tareas, altas de empleados y usuarios, y bloqueos de la política.
Los agentes `odoo-analista` y `odoo-ventas` se probaron de punta a punta con
Claude Code: cifras idénticas a la consulta directa, pregunta ante productos
ambiguos y no escribe sin confirmación.
