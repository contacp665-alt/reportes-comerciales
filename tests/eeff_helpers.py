import os, glob, re

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DATA_DIR = os.environ.get("EEFF_DATA", os.path.join(RAIZ, "data_eeff"))


def buscar(*patrones):
    for p in patrones:
        r = sorted(glob.glob(os.path.join(DATA_DIR, p)))
        if r:
            return r[0]
    return None


def norm(s):
    return re.sub(r"\s+", " ", str(s)).strip().lower().rstrip("-").strip()


def valor_fila(ws, texto, col, exacto=False, desde=1):
    t0 = norm(texto)
    for r in range(desde, ws.max_row + 1):
        t, v = ws.cell(r, 2).value, ws.cell(r, col).value
        if t and isinstance(v, (int, float)):
            n = norm(t)
            if (n == t0) if exacto else (t0 in n):
                return float(v)
    return None
