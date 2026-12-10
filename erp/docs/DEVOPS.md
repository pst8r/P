# Proceso DevOps del ERP en GitHub

Ciclo **Planear → Codificar → Construir → Probar → Liberar → Desplegar →
Operar → Monitorear**, implementado con GitHub (Issues, PRs, Actions,
Environments, Packages/GHCR, Releases) y Docker.

## 1. Principios

1. **Todo como código**: imagen, configuración por entorno, infraestructura
   (Compose + nginx), pipeline y personalizaciones de Odoo viven en git.
2. **Construir una vez, promover siempre**: la imagen que se probó en
   desarrollo es *byte a byte* la que llega a pruebas y producción; solo cambia
   la etiqueta. Nunca se reconstruye para producción.
3. **Nada llega a producción sin pasar por pruebas** (el pipeline lo impone)
   **ni sin aprobación humana** (environment `production`).
4. **Secretos fuera de git**: contraseñas en el `.env` de cada servidor y
   credenciales de despliegue en los *environment secrets* de GitHub.
5. **Todo despliegue es reversible**: respaldo previo automático y rollback.

## 2. Flujo de trabajo (ramas y PR)

Trunk-based con ramas cortas: `main` es la única rama de larga vida.

```
feature/crm-canal-origen ──PR──▶ main ──▶ (auto) DESARROLLO
                                  │
                         tag erp-v1.2.0-rc.1 ──▶ PRUEBAS (UAT)
                                  │
                         tag erp-v1.2.0 ──aprobación──▶ PRODUCCIÓN
```

- Rama por cambio: `feat/…`, `fix/…`, `chore/…`, `hotfix/…`.
- Commits estilo [Conventional Commits](https://www.conventionalcommits.org/es/):
  `feat(crm): canal de origen en oportunidades`, `fix(ventas): …`.
- Todo cambio entra por **pull request** a `main` con el CI en verde y al menos
  una revisión (protección de rama, ver §6).
- Cada PR añade su línea en `CHANGELOG.md` bajo `[Unreleased]`.

## 3. Versionado

**SemVer** para el ERP completo, en `erp/VERSION`:

| Cambio | Ejemplo | Sube |
|---|---|---|
| Rompe compatibilidad, migración de datos manual, cambio de serie de Odoo | 19 → 20 | MAJOR `2.0.0` |
| Nueva funcionalidad, app nueva, campo nuevo | canal de origen | MINOR `1.1.0` |
| Corrección, parche de imagen base de Odoo | | PATCH `1.0.1` |

- Etiquetas git: `erp-vX.Y.Z-rc.N` (candidato) y `erp-vX.Y.Z` (final). El
  prefijo `erp-` separa estas versiones de otras herramientas del repositorio.
- Los módulos propios llevan la versión de Odoo delante, como exige Odoo:
  `19.0.X.Y.Z`. Cuando su versión cambia, Odoo ejecuta la actualización.
- `scripts/release.sh X.Y.Z` actualiza `VERSION` y los manifests;
  `scripts/check_version.py` (en el CI) comprueba que todo coincida.

## 4. Pipeline (GitHub Actions)

| Workflow | Disparador | Qué hace |
|---|---|---|
| `erp-ci.yml` | PR que toca `erp/` | ruff, XML, shellcheck, coherencia de versiones, `docker compose config` de los 3 entornos, build de la imagen, instalación de los módulos en una base nueva y pruebas de Odoo |
| `erp-cd.yml` | push a `main` / etiqueta `erp-v*` | planifica entorno según la referencia → CI → publica imagen en GHCR (o la re-etiqueta) → despliega → crea GitHub Release |
| `erp-deploy.yml` | llamado por CD o manual | copia compose/scripts al servidor por SSH, ejecuta `scripts/deploy.sh`, smoke test contra `/web/health` |
| `dependabot.yml` | semanal | PR con nuevas imágenes de Odoo (parches), PostgreSQL, nginx y versiones de Actions |

```mermaid
flowchart LR
  PR[Pull request] --> CI{CI}
  CI -->|verde + revisión| M[merge a main]
  M --> B[build p-erp:sha-abc1234] --> DEV[(Desarrollo)]
  M -. tag erp-vX.Y.Z-rc.N .-> RC[re-etiqueta X.Y.Z-rc.N] --> TEST[(Pruebas)]
  TEST -. UAT OK, tag erp-vX.Y.Z .-> GATE{{Aprobación}} --> REL[re-etiqueta X.Y.Z / stable] --> PROD[(Producción)]
```

Reglas que el pipeline hace cumplir:

- Una etiqueta debe apuntar a un commit que ya está en `main`.
- La etiqueta debe coincidir con `erp/VERSION`.
- `erp-vX.Y.Z` solo se acepta si ese mismo commit tiene un `erp-vX.Y.Z-rc.N`
  (lo que va a producción es exactamente lo validado en pruebas).
- El despliegue manual a producción solo admite versiones finales `X.Y.Z`.
- Un despliegue por entorno a la vez (`concurrency`).

### Qué hace `scripts/deploy.sh` en el servidor

1. Descarga la imagen nueva.
2. Detiene Odoo y hace **respaldo** (base + filestore) — ventana de mantenimiento corta.
3. Base vacía → instala `biz_base` + `ODOO_EXTRA_MODULES`. Base existente →
   `-u biz_base` (o `-u all` si cambió la versión base de Odoo).
4. Arranca la nueva versión y espera el health check.
5. Si falla el paso 3 o 4: **restaura el respaldo y vuelve a la imagen
   anterior** automáticamente, y el job queda en rojo.
6. Registra el resultado en `deploy-history.log`.

## 5. Procedimientos

### Liberar una versión

```bash
git switch -c chore/release-1.2.0 main
erp/scripts/release.sh 1.2.0
# Mueve lo de [Unreleased] a "## [1.2.0] - AAAA-MM-DD" en erp/CHANGELOG.md
git commit -am "chore(erp): release 1.2.0" && git push -u origin HEAD   # PR -> merge
git switch main && git pull
git tag erp-v1.2.0-rc.1 && git push origin erp-v1.2.0-rc.1             # -> PRUEBAS
# UAT en pruebas. ¿Bugs? fix por PR, merge, y erp-v1.2.0-rc.2 sobre el nuevo commit.
git tag erp-v1.2.0 && git push origin erp-v1.2.0                       # -> PRODUCCIÓN (aprobar en Actions)
```

### Hotfix urgente

Igual que una versión, subiendo PATCH (`1.2.1`): rama `hotfix/…` → PR → merge →
`erp-v1.2.1-rc.1` (verificación rápida en pruebas) → `erp-v1.2.1`.

### Rollback

- **Automático** si el despliegue falla (ver §4).
- **Manual** (el error aparece después): Actions → *ERP · Deploy* → *Run
  workflow* → `production` + versión anterior (`1.1.0`). Si la versión nueva
  migró datos, restaura además el respaldo `pre-deploy` en el servidor:
  `scripts/restore.sh backups/<fecha>-pre-deploy`.

### Refrescar pruebas con datos de producción

```bash
# en producción
scripts/backup.sh refresh-test
# copia la carpeta al servidor de pruebas (scp/rsync) y allí:
scripts/restore.sh backups/<carpeta>      # neutraliza: sin correos, crons ni pagos reales
```

### Actualizar Odoo

- **Parches** (misma serie 19.0): Dependabot abre un PR cambiando la fecha del
  `FROM odoo:19.0-AAAAMMDD`. Al desplegarlo, `deploy.sh` detecta el cambio y
  ejecuta `-u all`. Sube PATCH.
- **Serie nueva** (19 → 20): proyecto planificado — rama propia, adaptar módulos,
  migrar una copia de producción en pruebas (Odoo Community no trae script de
  migración: usar [OpenUpgrade](https://github.com/OCA/OpenUpgrade)), versión MAJOR.

## 6. Configuración única en GitHub

1. **Settings → Environments**: crear `development`, `testing`, `production`.
   - `production`: *Required reviewers* (tú) y *Deployment branches and tags*
     → solo etiquetas `erp-v*`. `testing`: solo etiquetas `erp-v*`.
     `development`: solo `main`.
   - En cada uno, **secrets**: `SSH_HOST`, `SSH_USER`, `SSH_PRIVATE_KEY`,
     `SSH_KNOWN_HOSTS` (salida de `ssh-keyscan -H <host>`), opcional `SSH_PORT`.
   - **Variables**: `ERP_URL` (p. ej. `https://erp.tu-dominio.com`, activa el
     smoke test) y `DEPLOY_PATH` (por defecto `/opt/erp`).
2. **Settings → Rules → Rulesets** para `main`: requerir PR, 1 aprobación,
   checks `Lint y validaciones` y `Pruebas Odoo`, bloquear force-push.
   Ruleset de etiquetas `erp-v*`: solo administradores pueden crearlas/borrarlas.
3. **Packages**: la imagen se publica en `ghcr.io/<owner>/p-erp`. El despliegue
   inicia sesión en GHCR en el servidor con el token efímero del job y la cierra al terminar.
4. **Settings → Code security**: activar Dependabot alerts y secret scanning.

## 7. Preparar un servidor (una vez por entorno)

Ubuntu 24.04 LTS con Docker. Tamaño orientativo: dev/test 2 vCPU · 4 GB;
prod 4 vCPU · 8 GB · SSD (≈25 usuarios), más disco para respaldos.

```bash
# como root
apt-get update && apt-get install -y docker.io docker-compose-v2 ufw
adduser --disabled-password --gecos "" deploy && usermod -aG docker deploy
install -d -o deploy -g deploy -m 750 /opt/erp
ufw allow OpenSSH && ufw allow 80,443/tcp && ufw enable

# como deploy
mkdir -p ~/.ssh && echo "<clave pública del pipeline>" >> ~/.ssh/authorized_keys
cd /opt/erp
# copia erp/env/<entorno>.env.example como .env y rellena contraseñas
chmod 600 .env
# pruebas/producción: certificados TLS en /opt/erp/nginx/certs/{fullchain,privkey}.pem
```

El primer despliegue (merge a `main` o etiqueta) crea la base e instala las apps.

## 8. Operar y monitorear

- **Respaldos**: además del pre-despliegue, programa uno diario
  (`crontab -e` como `deploy`): `15 3 * * * cd /opt/erp && scripts/backup.sh daily >> backups/cron.log 2>&1`
  y copia `backups/` fuera del servidor (S3, otro host). Prueba restaurar cada mes en pruebas.
- **Salud**: `GET /web/health` (lo usa el health check de Docker y el smoke
  test). Conecta un monitor externo (UptimeRobot, Better Stack, etc.) a esa URL.
- **Logs**: `scripts/erp.sh logs -f odoo` (rotados en producción).
- **Historial**: `deploy-history.log` en cada servidor y *Deployments* en GitHub.

## 9. Agentes de Claude Code para operar la plataforma

En `.claude/agents/` hay subagentes que Claude Code carga al abrir una sesión en
este repositorio (local o en la nube). Se invocan pidiéndolo en lenguaje natural
("usa el erp-release-manager para preparar la 1.2.0") o dejando que Claude elija
según la tarea. Cada uno tiene solo las herramientas que necesita.

| Agente | Para qué | Puede modificar | Límites |
|---|---|---|---|
| `erp-release-manager` | Propone el salto SemVer, actualiza `VERSION`, manifests y `CHANGELOG`, deja los comandos de etiquetado | Archivos de `erp/` y commits locales | No crea etiquetas ni PR sin que lo pidas |
| `erp-odoo-developer` | Campos, vistas, apps nuevas, módulos `biz_*`, con pruebas y `ci-test.sh` | Código en `erp/addons/` | Sin módulos Enterprise, sin tocar el core de Odoo |
| `erp-deploy-operator` | Estado de despliegues por entorno, logs de fallos, rollback/redespliegue vía `erp-deploy.yml` | Nada en el repo; lanza workflows con tu confirmación | No aprueba producción, no toca secretos |
| `erp-ci-doctor` | Reproduce y corrige fallos del CI | Código y configuración del ERP | Nunca desactiva pruebas ni linters para pasar |
| `erp-platform-auditor` | Auditoría de seguridad/configuración, salud en vivo, PR de Dependabot, preparación para producción | Nada (solo lectura) | Informe con evidencias; lo no verificable se declara |

Ejemplos de uso:

- "¿Qué versión toca? Prepara el release." → `erp-release-manager`
- "Agrega al CRM un campo de presupuesto estimado del cliente." → `erp-odoo-developer`
- "¿Qué hay en producción y por qué falló el último deploy a pruebas?" → `erp-deploy-operator`
- "El CI del PR #12 está en rojo." → `erp-ci-doctor`
- "Haz la auditoría antes de salir a producción." → `erp-platform-auditor`

Las acciones con efecto fuera del repositorio (etiquetas, despliegues,
rollbacks) siempre requieren tu confirmación explícita, y la aprobación de
producción sigue siendo humana en GitHub.

## 10. Agentes funcionales de Odoo (operación del negocio)

Además de los agentes de plataforma, hay agentes que **operan los módulos de
Odoo** a través de un servidor MCP propio (`erp/mcp/odoo_mcp.py`) que usa la
API JSON-2 con la API key de un usuario de integración: `odoo-crm`,
`odoo-ventas`, `odoo-contabilidad`, `odoo-inventario`, `odoo-compras`,
`odoo-proyectos`, `odoo-rrhh`, `odoo-analista` (solo lectura) y `odoo-admin`.
Producción es de solo lectura por defecto, cada escritura requiere tu
aprobación y queda auditada. Guía completa en [`erp/mcp/README.md`](../mcp/README.md);
recetas probadas en [`erp/mcp/RECETAS.md`](../mcp/RECETAS.md).
