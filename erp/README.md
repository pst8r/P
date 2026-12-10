# ERP — CRM/ERP del negocio sobre Odoo Community

CRM + ERP basado en [Odoo Community 19.0](https://github.com/odoo/odoo) (LGPL-3),
empaquetado en Docker, con tres entornos (**desarrollo**, **pruebas**, **producción**)
y un proceso de versionado y despliegue DevOps sobre GitHub Actions.

Apps incluidas (módulo `biz_base`): **Contactos, Calendario, CRM, Ventas,
Facturación/Contabilidad, Compras, Inventario, Proyectos y Empleados**.
Se pueden sumar más por entorno con `ODOO_EXTRA_MODULES` (p. ej. `l10n_mx` para
la localización fiscal de México, `mrp`, `point_of_sale`, `website`, `hr_holidays`).

> Agentes de Claude para operar los módulos (CRM, ventas, contabilidad…):
> **[mcp/README.md](mcp/README.md)**.
>
> El proceso completo (ramas, versiones, pipeline, configuración de GitHub,
> servidores, rollback) está en **[docs/DEVOPS.md](docs/DEVOPS.md)**.

## Arranque rápido (desarrollo en tu equipo)

Requisitos: Docker con Compose v2.

```bash
cd erp
cp env/dev.env.example .env        # edita las contraseñas
docker compose --env-file .env -f compose.yaml -f compose.dev.yaml build
scripts/init-db.sh                 # crea la base e instala las apps (añade --demo para datos de ejemplo)
scripts/erp.sh up -d
```

- Odoo: <http://localhost:8069> — usuario `admin`, contraseña `ERP_ADMIN_PASSWORD` de tu `.env`.
- Correos enviados (atrapados, nunca salen): <http://localhost:8025>
- Con `ERP_HOT_RELOAD=1` el código de `addons/` se monta en caliente.

Comandos útiles:

| Acción | Comando |
|---|---|
| Logs | `scripts/erp.sh logs -f odoo` |
| Correr pruebas como en CI | `scripts/ci-test.sh` |
| Actualizar un módulo tras cambiarlo | `scripts/erp.sh run --rm odoo odoo -u biz_base --stop-after-init` |
| Respaldo | `scripts/backup.sh` |
| Restaurar (neutraliza fuera de prod) | `scripts/restore.sh backups/<carpeta>` |
| Desplegar una imagen | `scripts/deploy.sh ghcr.io/<owner>/p-erp:1.2.0` |
| Preparar versión | `scripts/release.sh 1.2.0` |

## Entornos

| | Desarrollo | Pruebas (staging/UAT) | Producción |
|---|---|---|---|
| Compose | `compose.dev.yaml` | `compose.test.yaml` | `compose.prod.yaml` |
| Config Odoo | `config/dev.conf` | `config/test.conf` | `config/prod.conf` |
| Se despliega con | cada merge a `main` | etiqueta `erp-vX.Y.Z-rc.N` | etiqueta `erp-vX.Y.Z` + aprobación |
| Imagen | `p-erp:sha-<commit>` | `p-erp:X.Y.Z-rc.N` | `p-erp:X.Y.Z` / `stable` |
| Procesos | 1 (modo hilo) | workers + nginx | workers + nginx + TLS |
| Correo | Mailpit (atrapado) | Mailpit (atrapado) | SMTP real |
| Gestor de BD | visible | oculto | oculto |
| Datos | demo / copia neutralizada | copia neutralizada de prod | reales |

## Estructura

```
erp/
├── Dockerfile               # Odoo 19 + addons propios (una imagen para los 3 entornos)
├── VERSION / CHANGELOG.md   # versión SemVer del ERP e historial
├── compose.yaml             # base: PostgreSQL 17 + Odoo
├── compose.{dev,test,prod}.yaml, compose.local.yaml
├── config/{dev,test,prod}.conf   # plantillas odoo.conf (secretos vía variables)
├── env/*.env.example        # variables por entorno (el .env real no se versiona)
├── nginx/odoo.conf.template # proxy inverso con TLS y websocket
├── addons/biz_base/         # módulo raíz: apps instaladas + personalizaciones + tests
├── docker/                  # entrypoint que genera odoo.conf por entorno
├── scripts/                 # init, backup, restore, deploy (con rollback), release, CI, API keys
├── mcp/                     # servidor MCP para agentes funcionales + recetas + pruebas
└── docs/DEVOPS.md           # proceso DevOps completo
```

## Licencia

Odoo Community es LGPL-3; los módulos propios de `addons/` también se publican
como LGPL-3. Odoo Enterprise (apps de pago) no se incluye.
