# Changelog — ERP

Formato basado en [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/);
versionado [SemVer](https://semver.org/lang/es/). Etiquetas git: `erp-vX.Y.Z`.

## [Unreleased]

## [1.0.0] - 2026-12-10
### Añadido
- Imagen Docker basada en Odoo Community 19.0 con el módulo `biz_base`
  (CRM, Ventas, Facturación, Compras, Inventario, Proyectos, Empleados).
- Campo **Canal de origen** en oportunidades del CRM.
- Entornos de desarrollo, pruebas y producción (Docker Compose).
- CI/CD en GitHub Actions: pruebas en cada PR, despliegue automático a
  desarrollo, candidatos a pruebas y producción con aprobación.
- Scripts de respaldo, restauración (con neutralización) y despliegue con rollback.
