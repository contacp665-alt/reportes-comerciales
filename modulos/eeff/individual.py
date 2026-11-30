"""Reporte individual por empresa (formato del modelo): B.G. y G.P. a 4 periodos, lineas de negocio, anexos y validaciones.
Todo en soles enteros (ver redondeo.py)."""
from dataclasses import dataclass, field
import calendar

from . import config as C
from .empresa import estado_empresa
from .resultados import seccion
from .redondeo import rnd, redondear_bg, redondear_gp, K_RES_EJERCICIO
from .lineas_negocio import distribuir

MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "setiembre", "octubre", "noviembre", "diciembre"]
ABREV = ["Ene", "Feb", "Mar", "Abr", "May", "Jun", "Jul", "Ago", "Set", "Oct", "Nov", "Dic"]
LEGAL = {v: k for k, v in C.NOMBRES_VENDEDOR.items()}

# Nombres de rubro como en el modelo de reporte individual
NOMBRE_G2 = {("100", "010"): "Efectivo y Equivalente de Efectivo", ("100", "020"): "Cuentas por Cobrar Comerciales (Neto)",
             ("100", "030"): "Otras Cuentas por Cobrar", ("100", "040"): "Existencias", ("100", "050"): "Gastos Pagados por Anticipado",
             ("100", "060"): "Propiedad, Planta y Equipo (Neto)", ("100", "070"): "Activos Intangibles (Neto)",
             ("200", "010"): "Sobregiros Bancarios", ("200", "020"): "Cuentas por Pagar Comerciales", ("200", "030"): "Otras Cuentas por Pagar",
             ("200", "040"): "Parte Corriente de Deudas a Largo Plazo", ("200", "050"): "Deudas a Largo Plazo", ("200", "060"): "Impuesto a la Renta Diferido"}
CORRIENTE = {"100": [("100", g) for g in ("010", "020", "030", "040", "050")], "200": [("200", g) for g in ("010", "020", "030", "040")]}
NO_CORRIENTE = {"100": [("100", "060"), ("100", "070")], "200": [("200", "050"), ("200", "060")]}
PATRIMONIO = [("Capital", [("300", "010", "001"), ("300", "010", "002")]), ("Reserva Legal", [("300", "010", "003")]),
              ("Resultados Acumulados (incl. resultado del periodo)", [("300", "010", "004"), ("300", "010", "005"), K_RES_EJERCICIO])]


def prev(p):
    return (p[0] - 1, 12) if p[1] == 1 else (p[0], p[1] - 1)


def fecha_fin(anio, mes):
    return f"{calendar.monthrange(anio, mes)[1]:02d} de {MESES[mes - 1]} de {anio}"


def totales_gp(lineas, ir):
    """lineas: clave -> entero (signo de reporte). ir: entero positivo (gasto). Totales como suma de lineas redondeadas."""
    s = {}
    for k, v in lineas.items():
        s[seccion(k)] = s.get(seccion(k), 0) + v
    t = dict(ventas=s.get("VENTAS", 0), costo=s.get("COSTO", 0), adm=s.get("ADM", 0), vta=s.get("VTA", 0), otros=s.get("OTROS_ING", 0),
             ifin=s.get("ING_FIN", 0), gfin=s.get("GAST_FIN", 0), dc=s.get("DC", 0), ir=-int(ir))
    t["ub"] = t["ventas"] + t["costo"]
    t["uop"] = t["ub"] + t["adm"] + t["vta"] + t["otros"]
    t["uai"] = t["uop"] + t["ifin"] + t["gfin"] + t["dc"]
    t["un"] = t["uai"] + t["ir"]
    return t


@dataclass
class ReporteIndividual:
    emp: str
    nombre: str
    anio: int
    mes: int
    gp_cols: list            # 4 x dict(etiqueta, lineas, ir)
    bg_cols: list            # 4 x dict(etiqueta, bg, ajuste)
    et_gp: dict
    et_bg: dict
    mae: dict
    lineas: dict = None      # {"nombres": [...], "mat": {...}} o None
    validaciones: list = field(default_factory=list)


def _vacio():
    return None


def construir(df, ctx, emp, anio, mes, lineas_negocio=None):
    P0 = (anio, mes)
    P1 = prev(P0)
    P1b = prev(P1)
    P2 = (anio - 1, 12)
    P3 = (anio - 1, mes)
    est = {p: estado_empresa(df, ctx, emp, *p) for p in {P0, P1, P1b, P2, P3}}
    if est[P0] is None:
        raise ValueError(f"Sin DATA de {emp} para {anio}-{mes:02d}")
    val = [dict(v) for v in est[P0].validaciones]
    for nom, p in (("mes anterior", P1), ("diciembre anterior", P2), ("mismo mes del año anterior", P3)):
        if est[p] is None:
            val.append(dict(grupo="Empresas", check=f"{emp}: DATA del {nom} ({p[0]}-{p[1]:02d})", detalle="Sin filas: columna en cero", valor=None, estado="ALERTA"))

    def acum(p):
        e = est[p]
        if e is None:
            return {}, 0
        return redondear_gp(e.gp, e.ir)

    def mes_(p):
        e = est[p]
        return {} if e is None else redondear_gp(e.gp_mes, 0)[0]

    ia0, ia1, ia1b = acum(P0)[1], acum(P1)[1], acum(P1b)[1]
    ir_m0 = ia0 - (ia1 if P0[1] > 1 else 0)
    ir_m1 = ia1 - (ia1b if P1[1] > 1 else 0)
    L = lambda p: f"{ABREV[p[1] - 1]}-{p[0]}"
    gp_cols = [dict(etiqueta=f"Mes actual ({L(P0)})", lineas=mes_(P0), ir=ir_m0),
               dict(etiqueta=f"Mes anterior ({L(P1)})", lineas=mes_(P1), ir=ir_m1),
               dict(etiqueta=f"Acumulado a {MESES[mes - 1]} {anio}", lineas=acum(P0)[0], ir=ia0),
               dict(etiqueta=f"Acumulado a {MESES[mes - 1]} {anio - 1}", lineas=acum(P3)[0], ir=acum(P3)[1])]
    bg_cols = []
    for p, et in ((P0, f"Al {fecha_fin(*P0)}"), (P1, f"Al {fecha_fin(*P1)}"), (P2, f"Al {fecha_fin(*P2)}"), (P3, f"Al {fecha_fin(*P3)}")):
        e = est[p]
        if e is None:
            bg_cols.append(dict(etiqueta=et, bg={}, ajuste=0))
            continue
        lin, ir = acum(p)
        un = totales_gp(lin, ir)["un"]
        r, aj = redondear_bg(e.bg, un)
        bg_cols.append(dict(etiqueta=et, bg=r, ajuste=aj))
        val.append(dict(grupo="Redondeo", check=f"{emp}: balance cuadra exacto tras redondear ({p[0]}-{p[1]:02d})",
                        detalle=f"Ajuste absorbido en Resultados Acumulados: {aj:+d}", valor=aj, estado="OK" if abs(aj) <= 5 else "ALERTA"))
    rep = ReporteIndividual(emp, LEGAL.get(emp, emp), anio, mes, gp_cols, bg_cols, ctx.et_gp, ctx.etiquetas_bg(), ctx.mae, None, val)
    if lineas_negocio and emp in lineas_negocio:
        le = lineas_negocio[emp]
        t = totales_gp(gp_cols[2]["lineas"], gp_cols[2]["ir"])
        mat, v = distribuir(le, dict(ventas=t["ventas"], costo=t["costo"], adm=t["adm"], vta=t["vta"], otros=t["otros"],
                                     ifin=t["ifin"], gfin=t["gfin"], dc=t["dc"], ir=t["ir"]))
        rep.lineas = {"nombres": le.nombres, "mat": mat}
        rep.validaciones += v
    elif lineas_negocio is not None and emp in ("IS", "RS", "TS"):
        rep.validaciones.append(dict(grupo="Líneas de negocio", check=f"{emp}: falta la hoja de líneas de negocio", detalle="El archivo cargado no trae la hoja de esta empresa", valor=None, estado="ALERTA"))
    elif emp in ("IS", "RS", "TS"):
        rep.validaciones.append(dict(grupo="Líneas de negocio", check=f"{emp}: sin archivo de líneas de negocio", detalle="Cárgalo en la barra lateral para ver el estado por línea", valor=None, estado="INFO"))
    else:
        rep.validaciones.append(dict(grupo="Líneas de negocio", check=f"{emp}: sin reparto por línea de negocio", detalle="Requiere el cuadro de distribución de la empresa (aún no incorporado)", valor=None, estado="INFO"))
    return rep
