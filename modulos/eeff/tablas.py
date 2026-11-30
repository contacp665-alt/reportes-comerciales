"""Tablas (DataFrames) para mostrar en pantalla. Mismas cifras y jerarquia que los Excel."""
import pandas as pd

from . import config as C
from .jerarquia import construir
from .resultados import seccion
from .bancos import SECCIONES_LINEAS


def _cab(e):
    return f"{e.anio}-{e.mes:02d}", f"{e.anio - 1}-{e.mes:02d}"


def secciones_gp(gp_a, gp_p, et):
    por = {}
    for k in sorted(set(gp_a) | set(gp_p or {})):
        va, vp = gp_a.get(k, 0.0), (gp_p or {}).get(k, 0.0)
        if abs(va) > 0.005 or abs(vp) > 0.005:
            por.setdefault(seccion(k), []).append((k, et.get(k, "-".join(k)), va, vp))
    return [dict(cod=c, nombre=n, lineas=por.get(c, []), a=sum(x[2] for x in por.get(c, [])), p=sum(x[3] for x in por.get(c, [])))
            for c, n in SECCIONES_LINEAS]


def _fin(filas, e):
    comp = e.gp_p is not None
    cab_a, cab_p = _cab(e)
    cols = ["Concepto", cab_a] + ([cab_p] if comp else []) + ["tipo"]
    df = pd.DataFrame(filas, columns=["Concepto", cab_a, cab_p, "tipo"])
    return df[cols]


def df_gp(e):
    """Estado de resultados por funcion (como la hoja G.P. de bancos)."""
    S = {s["cod"]: s for s in secciones_gp(e.gp_a, e.gp_p, e.et_gp)}
    ir_a, ir_p = -float(e.ir_a), -float(e.ir_p)
    f = []

    def linea(nom, a, p, tipo="linea"):
        f.append((nom, a, p, tipo))
        return a, p

    def suma(*xs):
        return sum(x[0] for x in xs), sum(x[1] for x in xs)

    v = linea("Ventas Netas", S["VENTAS"]["a"], S["VENTAS"]["p"])
    c = linea("Costo de Ventas", S["COSTO"]["a"], S["COSTO"]["p"])
    ub = linea("UTILIDAD BRUTA", *suma(v, c), tipo="total")
    ad = linea("Gastos Administrativos", S["ADM"]["a"], S["ADM"]["p"])
    vt = linea("Gastos de Venta", S["VTA"]["a"], S["VTA"]["p"])
    oi = linea("Otros Ingresos", S["OTROS_ING"]["a"], S["OTROS_ING"]["p"])
    uo = linea("UTILIDAD OPERATIVA", *suma(ub, ad, vt, oi), tipo="total")
    ifn = linea("Ingresos Financieros", S["ING_FIN"]["a"], S["ING_FIN"]["p"])
    gf = linea("Gastos Financieros", S["GAST_FIN"]["a"], S["GAST_FIN"]["p"])
    dc = linea("Diferencia de Cambio Neto", S["DC"]["a"], S["DC"]["p"])
    uai = linea("UTILIDAD ANTES DE IMPUESTOS", *suma(uo, ifn, gf, dc), tipo="total")
    ir = linea("Impuesto a la Renta", ir_a, ir_p)
    linea("UTILIDAD NETA", *suma(uai, ir), tipo="total")
    return _fin(f, e)


def df_anexo_gp(e):
    f = []
    for s in secciones_gp(e.gp_a, e.gp_p, e.et_gp):
        f.append((s["nombre"], None, None, "seccion"))
        for _, nom, a, p in s["lineas"]:
            f.append(("   " + str(nom), a, p, "linea"))
        f.append((f"Total {s['nombre']}", s["a"], s["p"], "total"))
    f.append(("Impuesto a la Renta", -float(e.ir_a), -float(e.ir_p), "linea"))
    return _fin(f, e)


def _g2_totales(bg_a, bg_p, mae, fusion):
    A, P = dict(bg_a.items()), dict(bg_p.items()) if bg_p is not None else {}
    out = []
    for g2 in sorted({(k[0], k[1]) for k in mae if k[2] == "000" and k[1] != "000"}):
        if g2 in fusion:
            continue
        fuentes = [g2] + [o for o, d in fusion.items() if d == g2]
        a = sum(v for k, v in A.items() if (k[0], k[1]) in fuentes)
        p = sum(v for k, v in P.items() if (k[0], k[1]) in fuentes)
        if abs(a) > 0.005 or abs(p) > 0.005:
            out.append((g2, str(mae[(g2[0], g2[1], "000")]["Descripci\u00f3n Local"]), a, p))
    return out


def df_bg(e):
    """Estado de situacion financiera (como la hoja B.G.)."""
    f = []
    tot = {}
    for g1, nom in (("100", "ACTIVO"), ("200", "PASIVO"), ("300", "PATRIMONIO NETO")):
        f.append((nom, None, None, "seccion"))
        gs = [x for x in _g2_totales(e.bg_a, e.bg_p, e.mae, e.fusion or {}) if x[0][0] == g1]
        for _, t, a, p in gs:
            f.append(("   " + t, a, p, "linea"))
        tot[g1] = (sum(x[2] for x in gs), sum(x[3] for x in gs))
        f.append((f"TOTAL {nom}", tot[g1][0], tot[g1][1], "total"))
    f.append(("TOTAL PASIVO Y PATRIMONIO", tot["200"][0] + tot["300"][0], tot["200"][1] + tot["300"][1], "total"))
    f.append(("Control: activo - (pasivo + patrimonio)", tot["100"][0] - tot["200"][0] - tot["300"][0],
              tot["100"][1] - tot["200"][1] - tot["300"][1], "control"))
    cab_a, cab_p = _cab(e)
    comp = e.bg_p is not None
    cols = ["Concepto", cab_a] + ([cab_p] if comp else []) + ["tipo"]
    return pd.DataFrame(f, columns=["Concepto", cab_a, cab_p, "tipo"])[cols]


def df_anexo_bg(e):
    """Anexo del B.G. con la jerarquia por ' - ' (rubro | detalle)."""
    A, P = dict(e.bg_a.items()), dict(e.bg_p.items()) if e.bg_p is not None else {}
    f = []
    for g2 in sorted({(k[0], k[1]) for k in e.mae if k[2] == "000" and k[1] != "000"}):
        ks = sorted(k for k in set(A) | set(P) if (k[0], k[1]) == g2 and (abs(A.get(k, 0.0)) > 0.005 or abs(P.get(k, 0.0)) > 0.005))
        if not ks:
            continue
        titulo = str(e.mae[(g2[0], g2[1], "000")]["Descripci\u00f3n Local"])
        f.append((titulo.upper(), None, None, "seccion"))
        ta = tp = 0.0
        for fila in construir([(k, e.et_bg.get(k, "-".join(k)), A.get(k, 0.0)) for k in ks]):
            a = sum(A.get(k, 0.0) for k in fila["claves"])
            p = sum(P.get(k, 0.0) for k in fila["claves"])
            if fila["tipo"] != "detalle":
                ta, tp = ta + a, tp + p
            sang = {"rubro": "", "linea": "   ", "detalle": "      "}[fila["tipo"]]
            f.append((sang + fila["texto"], a, p, "rubro" if fila["tipo"] == "rubro" else "linea"))
        f.append((f"Total {titulo}", ta, tp, "total"))
    cab_a, cab_p = _cab(e)
    comp = e.bg_p is not None
    cols = ["Concepto", cab_a] + ([cab_p] if comp else []) + ["tipo"]
    return pd.DataFrame(f, columns=["Concepto", cab_a, cab_p, "tipo"])[cols]


def df_gp_combinado(r):
    """G.P. del combinado con una columna por empresa, suma, eliminaciones, combinado y ano anterior."""
    a, p = r.actual, r.anterior
    emp = [e for e in C.ORDEN if e in a.gp_r.columns]
    cols = emp + ["SUMA", "ELIM", "COMB"]
    ga = {k: row for k, row in a.gp_r.iterrows()}
    gp_prev = dict(p.gp_r["COMB"].items())
    por = {}
    for k in sorted(set(ga) | set(gp_prev)):
        va = ga.get(k)
        if (va is not None and max(abs(va[c]) for c in cols) > 0.005) or abs(gp_prev.get(k, 0.0)) > 0.005:
            por.setdefault(seccion(k), []).append(k)
    cab = emp + ["Suma empresas", "Eliminaciones", f"Combinado {a.anio}-{a.mes:02d}", f"Combinado {p.anio}-{p.mes:02d}"]
    filas, tot = [], {}

    def vec(k):
        va = ga.get(k)
        return [float(va[c]) if va is not None else 0.0 for c in cols] + [float(gp_prev.get(k, 0.0))]

    def suma(vs):
        return [sum(v[i] for v in vs) for i in range(len(cols) + 1)]

    def poner(nom, v, tipo):
        filas.append([nom] + v + [tipo])

    def seccion_filas(cod, nom):
        lin = por.get(cod, [])
        filas.append([nom] + [None] * (len(cols) + 1) + ["seccion"])
        for k in lin:
            poner("   " + str(r.etiquetas_gp.get(k, "-".join(k))), vec(k), "linea")
        tot[cod] = suma([vec(k) for k in lin]) if lin else [0.0] * (len(cols) + 1)
        poner(f"Total {nom}", tot[cod], "total")

    for cod, nom in SECCIONES_LINEAS[:2]:
        seccion_filas(cod, nom)
    tot["UB"] = suma([tot["VENTAS"], tot["COSTO"]])
    poner("UTILIDAD BRUTA", tot["UB"], "total")
    for cod, nom in SECCIONES_LINEAS[2:5]:
        seccion_filas(cod, nom)
    tot["UOP"] = suma([tot["UB"], tot["ADM"], tot["VTA"], tot["OTROS_ING"]])
    poner("UTILIDAD OPERATIVA", tot["UOP"], "total")
    for cod, nom in SECCIONES_LINEAS[5:]:
        seccion_filas(cod, nom)
    tot["UAI"] = suma([tot["UOP"], tot["ING_FIN"], tot["GAST_FIN"], tot["DC"]])
    poner("UTILIDAD ANTES DE IMPUESTOS", tot["UAI"], "total")
    ir = [-float(a.ir_r.get(e, 0)) for e in emp]
    ir_v = ir + [sum(ir), 0.0, sum(ir), -float(p.ir_r.sum())]
    poner("Impuesto a la Renta", ir_v, "linea")
    poner("UTILIDAD NETA", suma([tot["UAI"], ir_v]), "total")
    return pd.DataFrame(filas, columns=["Concepto"] + cab + ["tipo"])


def df_validaciones(vals):
    df = pd.DataFrame(vals, columns=["grupo", "check", "detalle", "valor", "estado"])
    df.columns = ["Grupo", "Control", "Detalle", "Valor", "Estado"]
    orden = {"ERROR": 0, "ALERTA": 1, "INFO": 2, "OK": 3}
    return df.sort_values("Estado", key=lambda s: s.map(orden), kind="stable").reset_index(drop=True)


def df_lineas(rep):
    """Estado de resultados por linea de negocio (solo empresas con archivo de lineas)."""
    if not rep.lineas:
        return None
    nombres, mat = rep.lineas["nombres"], rep.lineas["mat"]
    calc = {"UTILIDAD BRUTA", "UTILIDAD OPERATIVA", "UTILIDAD ANTES DE IMPUESTO A LA RENTA", "UTILIDAD NETA"}
    filas = []
    for conc, vals in mat.items():
        filas.append([conc] + list(vals) + [sum(vals), "total" if conc in calc else "linea"])
    return pd.DataFrame(filas, columns=["Concepto"] + [n.upper() for n in nombres] + ["TOTAL", "tipo"])
