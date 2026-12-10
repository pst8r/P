#!/usr/bin/env python3
"""Renderiza una plantilla odoo.conf sustituyendo ${VAR} y ${VAR:-defecto}.

Falla si una variable sin valor por defecto no está definida: así un secreto
olvidado detiene el arranque en lugar de dejar una contraseña vacía.
"""

import os
import re
import sys

PATTERN = re.compile(r"\$\{([A-Z0-9_]+)(?::-([^}]*))?\}")


def render(text: str) -> str:
    missing = []

    def repl(match):
        name, default = match.group(1), match.group(2)
        value = os.environ.get(name)
        if value is None or value == "":
            if default is None:
                missing.append(name)
                return ""
            return default
        return value

    out = PATTERN.sub(repl, text)
    if missing:
        sys.exit("Faltan variables de entorno: " + ", ".join(sorted(set(missing))))
    return out


def main() -> None:
    src, dst = sys.argv[1], sys.argv[2]
    with open(src, encoding="utf-8") as fh:
        rendered = render(fh.read())
    fd = os.open(dst, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        fh.write(rendered)


if __name__ == "__main__":
    main()
