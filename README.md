# P
Project Mgmt

## Contenido

- `2024 w4 Strategy.drawio` — diagrama de estrategia (draw.io).
- `monitor/` — **Monitor de movimientos bursátiles**: script en Python que calcula indicadores,
  clasifica tendencias, detecta setups y genera un dashboard HTML autocontenido con parámetros
  para definir estrategias de day trading. Ver [`monitor/README.md`](monitor/README.md).

- `nfl/` — **Dashboard NFL**: script en Python que consulta el marcador oficial en vivo, estima
  la probabilidad de cubrir el spread de cada partido y genera un dashboard HTML autocontenido
  que se refresca solo. Ver [`nfl/README.md`](nfl/README.md).

- `erp/` — **CRM/ERP del negocio sobre Odoo Community 19**: imagen Docker, entornos de
  desarrollo, pruebas y producción, y proceso DevOps en GitHub Actions (CI en cada PR,
  despliegue automático a desarrollo, candidatos a pruebas y producción con aprobación).
  Ver [`erp/README.md`](erp/README.md) y [`erp/docs/DEVOPS.md`](erp/docs/DEVOPS.md).
  Incluye agentes de Claude que operan los módulos de Odoo (CRM, ventas, contabilidad,
  inventario, compras, proyectos, RR. HH., administración): ver [`erp/mcp/README.md`](erp/mcp/README.md).

- `t8/` — **T8 IT Service Desk**: espacio de diseño de una plataforma de mesa de servicio
  agéntica (ITIL 4 + KCS v6). Actualmente solo documentación de arquitectura, sin código.
  Ver [`t8/README.md`](t8/README.md).

```bash
python3 monitor/stock_monitor.py --demo   # prueba sin red
python3 monitor/stock_monitor.py          # datos reales (pip install yfinance)

python3 nfl/nfl_dashboard.py              # jornada NFL en curso
python3 nfl/nfl_dashboard.py --demo       # prueba sin red
```
