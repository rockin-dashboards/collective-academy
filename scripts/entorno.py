"""Load credentials into os.environ without running a shell.

Reads ~/.zshrc as TEXT and picks out only the variables named below.
Never executes the file. No value is ever printed.
"""
import os
import re

PERMITIDAS = (
    "GOOGLE_ADS_DEVELOPER_TOKEN", "GOOGLE_ADS_CLIENT_ID",
    "GOOGLE_ADS_CLIENT_SECRET", "GOOGLE_ADS_REFRESH_TOKEN",
    "GOOGLE_ADS_MCC_ID",
    "META_CA_ACCESS_TOKEN",
)
PERFIL = os.path.expanduser("~/.zshrc")
_LINEA = re.compile(r"""^\s*export\s+([A-Z_][A-Z0-9_]*)\s*=\s*(.*?)\s*$""")


def cargar(perfil=PERFIL):
    faltan = [v for v in PERMITIDAS if not os.environ.get(v)]
    if not faltan:
        return []
    try:
        with open(perfil, encoding="utf-8", errors="replace") as fh:
            lineas = fh.readlines()
    except OSError:
        return faltan

    for linea in lineas:
        m = _LINEA.match(linea)
        if not m:
            continue
        nombre, valor = m.group(1), m.group(2)
        if nombre not in faltan:
            continue
        if valor[:1] not in ("'", '"'):
            valor = valor.split(" #")[0].strip()
        if len(valor) >= 2 and valor[0] == valor[-1] and valor[0] in ("'", '"'):
            valor = valor[1:-1]
        if valor:
            os.environ[nombre] = valor

    return [v for v in PERMITIDAS if not os.environ.get(v)]


def exigir(*nombres):
    """Load, then stop with a clear message if any named variable is missing."""
    cargar()
    faltan = [n for n in nombres if not os.environ.get(n)]
    if faltan:
        raise SystemExit(
            "Credentials missing from ~/.zshrc: " + ", ".join(faltan)
        )
