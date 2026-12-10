# CLAUDE.md

Guidance for AI assistants (Claude Code and others) working in this repository.

## What this repository is

**P** ("Project Mgmt") is a **project-management / strategy repository**, not a
software codebase. It holds planning artifacts — primarily
[draw.io](https://app.diagrams.net) diagrams — that capture business and product
strategy, plus one small tool: the **stock-movement monitor** in `monitor/`
(see below). There is **no build system, test suite, or dependency manifest**
here. Do not scaffold tooling unless the user explicitly asks.

Set expectations accordingly: tasks here are about **editing content and
diagrams**, and occasionally extending the monitor script.

## Repository layout

```
.
├── README.md                 # Repository overview
├── 2024 w4 Strategy.drawio    # draw.io strategy diagram (Week 4, 2024)
└── monitor/                  # Stock-movement monitor (Python + generated HTML dashboard)
    ├── README.md             # Usage, parameters and setup rules (Spanish)
    ├── config.json           # Watchlist, indicator/signal thresholds, risk parameters
    ├── stock_monitor.py      # Stdlib-only script; yfinance optional for live data
    └── output/               # Sample monitor.json / monitor.html generated with --demo
erp/                          # Odoo-based CRM/ERP: Docker, 3 environments, DevOps docs
.github/                      # ERP CI/CD workflows, Dependabot, PR template
.claude/agents/               # Subagents: ERP platform (erp-*) and Odoo business ops (odoo-*)
.mcp.json                     # MCP servers odoo / odoo-admin (erp/mcp/odoo_mcp.py)
```

- **`*.drawio` files** are diagrams.net documents: XML (`<mxfile>` /
  `<mxGraphModel>`) describing shapes, swimlanes, and connectors. They are
  plain UTF-8 text and diff/merge as text, but they are meant to be **viewed and
  edited visually** at <https://app.diagrams.net> or the diagrams.net desktop /
  VS Code extension.
- File names encode the time period and topic (e.g. `2024 w4 Strategy` =
  Week 4, 2024). Follow that convention when adding new diagrams.

### About the current diagram

`2024 w4 Strategy.drawio` is a **swimlane (BPMN-style) process flowchart**: a
`Pool` with `Lane 1`–`Lane 3`, decision nodes (`Yes` / `No` branches), and steps
covering a digital-product strategy (identifying problems on Quora, evaluating a
"PLR.ME" digital product). When asked about "the strategy" or "the process,"
this is the file to read.

## Working with `.drawio` files

- **Reading content:** the human-readable labels live in `value="..."`
  attributes of `<mxCell>` elements. To scan a diagram's text without opening it
  visually, extract those values. Note that labels may contain HTML entities
  (`&amp;nbsp;`, `&lt;br&gt;`) and inline HTML — decode them when summarizing.
- **Editing:** prefer editing in diagrams.net so geometry, IDs, and styling stay
  consistent. If you must edit the XML directly, change only `value` text and
  keep every `id`, `parent`, `source`, `target`, and `<mxGeometry>` intact —
  breaking an `id` or edge reference corrupts the diagram. Never renumber or
  reuse cell IDs.
- **Do not reformat** the XML wholesale (line wrapping, attribute reordering).
  diagrams.net writes long single-line elements on purpose; reformatting
  produces huge, unreviewable diffs.

### About the stock-movement monitor

`monitor/stock_monitor.py` downloads daily + intraday prices for the watchlist
in `monitor/config.json`, computes indicators (SMA/EMA, RSI, MACD, Bollinger,
ATR, ADX, RVOL, VWAP, opening range), classifies each instrument's trend,
detects day-trading setups (breakout, gap-and-go, pullback, mean reversion,
volatility squeeze, ORB) with entry/stop/target/position size, and writes
`monitor/output/monitor.json` + a self-contained `monitor.html` dashboard.

- Pure standard library; `yfinance` is optional (`--source auto|yfinance|stooq|demo`).
- `python3 monitor/stock_monitor.py --demo` regenerates the sample output
  offline with deterministic synthetic data — run it after changing the
  script or the HTML template, and commit the regenerated `output/` files.
- The HTML template lives inside the script (`HTML_TEMPLATE`) and must stay
  self-contained: no CDN scripts, no external fonts, hand-rolled SVG charts.
- Client-facing text in the dashboard is Spanish. It is an analysis tool, not
  investment advice; keep the disclaimer.

### About the NFL dashboard

`nfl/nfl_dashboard.py` reads ESPN's public NFL scoreboard API (scores, clock,
possession, spread/total/moneyline) plus two prediction markets — Polymarket
(Gamma API) and Kalshi (`KXNFLGAME` series) — models the final margin as a
normal distribution updated with each refresh, and writes `nfl/output/nfl.json`
plus a self-contained `nfl.html` dashboard with cover/push/win/total
probabilities, market-implied cover probabilities and a model/market consensus.
It also scores the user's own pick'em entry (Yahoo Pro Football Pick'em rules:
straight-up or against-the-spread, standard or confidence points, tiebreaker on
a game's combined total) against live results.

- Pure standard library; no dependencies. `--demo` builds the sample output
  offline with deterministic synthetic games.
- The dashboard carries the same model in JavaScript and queries the API from
  the browser, so it keeps refreshing without re-running the script. Keep the
  Python and JS implementations in sync when changing the model.
- `python3 nfl/nfl_dashboard.py --demo` regenerates the committed sample output
  — run it after changing the script or the HTML template.
- Sources are independent: each is fetched in parallel and a failure degrades to
  the previous reading rather than breaking the page. Market quotes are matched
  to games by team pair using the alias table in `TEAM_ALIASES`.
- Picks live in `nfl/picks.json` (git-ignored by habit, see `picks.example.json`)
  or in the browser's localStorage per season/phase/week; keys are `AWAY@HOME`.
  Keep the two honesty rules: auto-fill only touches games that have not started,
  and started games are locked by default.
- Official team colors live in `TEAM_META`; crests come from ESPN's logo CDN with
  a colored-badge fallback. This is a private dashboard — keep the note that the
  marks belong to the clubs, and do not add redistribution features.
- Same house rules as the monitor: no CDN scripts or fonts and hand-rolled SVG
  charts (team crests are the one allowed remote asset), Spanish client-facing
  text, and the "not betting advice" disclaimer stays.

### About the ERP (Odoo)

`erp/` packages **Odoo Community 19.0** (LGPL-3) as one Docker image with the
custom addon `erp/addons/biz_base` (its `depends` list = the business apps:
CRM, Sales, Invoicing, Purchase, Inventory, Project, Employees). The same image
is promoted through three environments (dev / test / prod), each defined by
`compose.yaml` + `compose.<env>.yaml` and `config/<env>.conf` (an odoo.conf
template whose `${VARS}` are filled from the server's `.env` at container start).
The full process is documented in `erp/docs/DEVOPS.md` (Spanish).

- Pipeline: `.github/workflows/erp-ci.yml` (PRs), `erp-cd.yml` (push to `main`
  → development; tag `erp-vX.Y.Z-rc.N` → testing; tag `erp-vX.Y.Z` → production
  with approval), `erp-deploy.yml` (SSH deploy, also manual rollback).
- Versioning: SemVer in `erp/VERSION`; addon manifests must be
  `19.0.X.Y.Z`; `erp/CHANGELOG.md` needs a `## [X.Y.Z]` section. Use
  `erp/scripts/release.sh X.Y.Z`; `scripts/check_version.py` enforces it in CI.
- "Tested" for the ERP means `erp/scripts/ci-test.sh` passes (installs the
  addons on a fresh DB and runs Odoo tests), plus `ruff check`, `ruff format
  --check`, `shellcheck` on the scripts and `actionlint` on the workflows.
- Never commit `erp/.env`, `.release.env`, `backups/` or TLS keys. Client-facing
  text and docs are Spanish. Do not add Odoo Enterprise modules.
- Platform-management subagents live in `.claude/agents/erp-*.md`
  (release manager, Odoo developer, deploy operator, CI doctor, read-only
  auditor); see `erp/docs/DEVOPS.md` §9. Keep their guardrails (no tags,
  deploys or PRs without explicit user confirmation; never approve production;
  never disable tests) when editing them.
- Functional Odoo agents (`.claude/agents/odoo-*.md`) operate the business
  modules through the stdlib MCP server `erp/mcp/odoo_mcp.py` (registered in
  `.mcp.json` as `odoo` and `odoo-admin`; JSON-2 API + user API key). Keep its
  policy layers (prod read-only by default, admin-only protected models, no
  `unlink`, audit log) and the agents' confirm-before-write rule. Recipes in
  `erp/mcp/RECETAS.md` are marked ✅ only when run against real Odoo 19; tests:
  `python3 -m unittest discover -s erp/mcp/tests`.
- Odoo 19 API notes: list views are `<list>`, demo data is opt-in
  (`--with-demo`), `odoo neutralize` makes a DB copy safe for non-prod.

## Development workflow

There is nothing to build, lint, or test for the diagrams. For the monitor,
"tested" means `--demo` runs without errors and the dashboard opens with no
console errors. "Done" means the change is made and committed.

### Git & branching

- **Never commit directly to `main`.** Do all work on a feature branch, then
  push that branch. Only open a pull request if the user explicitly asks.
- When this session is assigned a specific working branch, develop and push
  there; create it from the latest `main` if it does not exist.
- **Commit messages** in this repo have historically just named the artifact
  touched (e.g. `2024 w4 Strategy.drawio`). Prefer a slightly more descriptive
  message that says *what changed* (e.g.
  `Update Week 4 strategy: add PLR.ME evaluation branch`), while still naming
  the affected file/topic.
- Keep the working tree clean; commit the actual `.drawio` file, not exported
  images, unless the user asks for an export.

## Conventions & guardrails

- **Honesty over invention.** If asked to "analyze the codebase" or "run the
  tests," state plainly that this is a documents/diagram repository with no code
  — then help with the diagrams. Do not fabricate an architecture.
- **Preserve diagram integrity** (IDs, references, geometry) as described above.
- **Match existing naming** for new files (`YYYY wN <Topic>.drawio` or a clear
  equivalent) and update `README.md` if the repository's purpose broadens.
- **Ask before restructuring.** With so few files, reorganizing into folders or
  changing formats is a meaningful decision — confirm with the user first.
