## Qué cambia

<!-- Resumen corto y por qué. Enlaza el issue si existe (Closes #123). -->

## Tipo de cambio

- [ ] `feat` — nueva funcionalidad (sube MINOR)
- [ ] `fix` — corrección (sube PATCH)
- [ ] `feat!` / `BREAKING CHANGE` — rompe compatibilidad o requiere migración de datos (sube MAJOR)
- [ ] `chore` / `docs` / `ci` — sin impacto funcional

## Checklist (si toca `erp/`)

- [ ] Pruebas locales: `erp/scripts/ci-test.sh` en verde
- [ ] Si cambian modelos/vistas/datos: el módulo sube de versión al preparar el release (`scripts/release.sh`)
- [ ] Entrada en `erp/CHANGELOG.md` bajo `[Unreleased]`
- [ ] Sin secretos ni `.env` en el diff
- [ ] Probado en la base de desarrollo con datos realistas
