#!/usr/bin/env python3
"""Verifica la coherencia del versionado.

- VERSION es SemVer X.Y.Z.
- Cada módulo de addons/ declara "<serie Odoo>.X.Y.Z" (p. ej. 19.0.1.2.0).
- CHANGELOG.md tiene una sección ## [X.Y.Z].
- Con --tag erp-vX.Y.Z[-rc.N]: la etiqueta coincide con VERSION.

Uso: scripts/check_version.py [--tag erp-v1.2.0-rc.1]
"""

import argparse
import ast
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SEMVER = re.compile(r"^\d+\.\d+\.\d+$")
TAG = re.compile(r"^erp-v(?P<base>\d+\.\d+\.\d+)(?P<pre>-rc\.\d+)?$")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tag")
    args = parser.parse_args()
    errors = []

    version = (ROOT / "VERSION").read_text().strip()
    if not SEMVER.match(version):
        errors.append(f"VERSION '{version}' no es SemVer X.Y.Z")

    series = re.search(r"^FROM odoo:(\d+\.\d+)", (ROOT / "Dockerfile").read_text(), re.M)
    series = series.group(1) if series else "?"
    expected = f"{series}.{version}"
    for manifest in sorted((ROOT / "addons").glob("*/__manifest__.py")):
        declared = ast.literal_eval(manifest.read_text()).get("version")
        if declared != expected:
            errors.append(f"{manifest.parent.name}: version '{declared}' != '{expected}' (usa scripts/release.sh)")

    if f"## [{version}]" not in (ROOT / "CHANGELOG.md").read_text():
        errors.append(f"CHANGELOG.md no tiene la sección ## [{version}]")

    if args.tag:
        m = TAG.match(args.tag)
        if not m:
            errors.append(f"Etiqueta '{args.tag}' inválida: usa erp-vX.Y.Z o erp-vX.Y.Z-rc.N")
        elif m.group("base") != version:
            errors.append(f"La etiqueta {args.tag} no coincide con VERSION {version}")

    for e in errors:
        print(f"::error::{e}")
    if not errors:
        print(f"Versionado OK: {version} (módulos {expected})")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
