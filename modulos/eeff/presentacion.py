"""Reglas de presentacion parametrizadas (hoja `Presentacion` del Maestro, o valores por defecto de config).
Estandarizan la salida de cada empresa sin tocar el Maestro ni los totales."""
from . import config as C

COLUMNAS = ["empresa", "tipo", "origen", "contra", "condicion", "destino", "etiqueta", "desde", "hasta", "activo", "nota"]
TIPOS = {"REUBICAR_CUENTA", "REUBICAR_GRUPO", "COMPENSAR"}


def clave(txt):
    g = str(txt).strip().split("-")
    if len(g) != 3:
        raise ValueError(f"Grupo mal escrito en Presentacion: {txt!r} (use 100-030-900)")
    return tuple(x.strip() for x in g)


def _lista(txt):
    return [x.strip() for x in str(txt).replace(";", ",").split(",") if x.strip()]


def cargar(maestros):
    if "Presentacion" in maestros:
        filas = maestros["Presentacion"].to_dict("records")
    else:
        filas = [dict(r) for r in C.PRESENTACION_DEFECTO]
    reglas = []
    for f in filas:
        f = {c: str(f.get(c, "") or "").strip() for c in COLUMNAS}
        if not f["tipo"] or f["activo"].upper() == "NO":
            continue
        if f["tipo"].upper() not in TIPOS:
            raise ValueError(f"Tipo de regla desconocido en Presentacion: {f['tipo']!r}")
        f["tipo"] = f["tipo"].upper()
        f["empresa"] = f["empresa"].upper()
        reglas.append(f)
    return reglas


def vigentes(reglas, empresa, anio, mes):
    p = f"{anio}-{int(mes):02d}"
    return [r for r in reglas if r["empresa"] in (empresa.upper(), "*")
            and (not r["desde"] or p >= r["desde"]) and (not r["hasta"] or p <= r["hasta"])]


def etiquetas_virtuales(reglas):
    """Etiquetas de las lineas virtuales creadas por las reglas (para el Anexo BG)."""
    et = {}
    for r in reglas:
        if r["destino"] and r["etiqueta"] and r["tipo"].startswith("REUBICAR"):
            et[clave(r["destino"])] = r["etiqueta"]
    return et


def aplicar_a_cuentas(por_cta, amarre, reglas):
    """Devuelve (override cuenta->clave, descripcion de lo aplicado)."""
    ov, aplicado = {}, []
    for r in reglas:
        if r["tipo"] == "REUBICAR_CUENTA":
            for cta in _lista(r["origen"]):
                v = float(por_cta.get(cta, 0.0))
                if abs(v) < 0.005:
                    continue
                cond = r["condicion"].upper()
                if (cond == "DEUDOR" and v <= 0) or (cond == "ACREEDOR" and v >= 0):
                    continue
                ov[cta] = clave(r["destino"])
                aplicado.append((r["etiqueta"], cta, v))
        elif r["tipo"] == "REUBICAR_GRUPO":
            origen = clave(r["origen"])
            for cta, v in por_cta.items():
                if amarre.get(cta) == origen and abs(v) >= 0.005:
                    ov[cta] = clave(r["destino"])
                    aplicado.append((r["etiqueta"], cta, float(v)))
    return ov, aplicado


def aplicar_compensaciones(vals, por_cta, amarre, reglas):
    """vals: dict clave->valor natural. Compensa activo contra pasivo por el menor monto."""
    aplicado = []
    for r in reglas:
        if r["tipo"] != "COMPENSAR":
            continue
        act = sum(float(por_cta.get(c, 0.0)) for c in _lista(r["origen"]))
        pas = -sum(float(por_cta.get(c, 0.0)) for c in _lista(r["contra"]))
        if act <= 0.005 or pas <= 0.005:
            continue
        m = min(act, pas)
        ka, kp = amarre.get(_lista(r["origen"])[0]), amarre.get(_lista(r["contra"])[0])
        vals[ka] = vals.get(ka, 0.0) - m
        vals[kp] = vals.get(kp, 0.0) - m
        aplicado.append((r["etiqueta"], ",".join(_lista(r["origen"])), m))
    return aplicado
