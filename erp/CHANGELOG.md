# Changelog — ERP

Formato basado en [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/);
versionado [SemVer](https://semver.org/lang/es/). Etiquetas git: `erp-vX.Y.Z`.

## [Unreleased]
### Añadido
- Servidor MCP `erp/mcp/odoo_mcp.py` (API JSON-2 de Odoo 19) con niveles
  lectura/escritura/administración, bloqueo de borrado y auditoría.
- Agentes funcionales de Claude por área: CRM, ventas, contabilidad,
  inventario, compras, proyectos, RR. HH., analista (solo lectura) y administración.
- Recetas de operación probadas (`erp/mcp/RECETAS.md`) y `scripts/mcp-apikey.sh`.
- Agentes de plataforma (versiones, desarrollo Odoo, despliegues, CI, auditoría).

## [1.0.0] - 2026-12-10
### Añadido
- Imagen Docker basada en Odoo Community 19.0 con el módulo `biz_base`
  (CRM, Ventas, Facturación, Compras, Inventario, Proyectos, Empleados).
- Campo **Canal de origen** en oportunidades del CRM.
- Entornos de desarrollo, pruebas y producción (Docker Compose).
- CI/CD en GitHub Actions: pruebas en cada PR, despliegue automático a
  desarrollo, candidatos a pruebas y producción con aprobación.
- Scripts de respaldo, restauración (con neutralización) y despliegue con rollback.
