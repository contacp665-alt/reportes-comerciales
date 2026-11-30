"""Salida a Excel: G.P. Combinado, B.G. Combinado, Anexo BG, Eliminaciones, Validaciones y Reglas.
Totales y subtotales son formulas; las cifras del motor son valores (azul), los enlaces entre hojas van en verde."""
import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter as L

from . import config as C
from .jerarquia import construir
from .combinado import K_RES_EJERCICIO

FONT = "Arial"
NUM = '#,##0;(#,##0);"-"'          # soles enteros (estados financieros)
NUM2 = '#,##0.00;(#,##0.00);"-"'      # con decimales (libro de eliminaciones, validaciones)
AZUL, NEGRO, VERDE = "0000FF", "000000", "008000"
HDR = PatternFill("solid", fgColor="1F3864")
SUB = PatternFill("solid", fgColor="D9E1F2")
TOT = PatternFill("solid", fgColor="BDD7EE")
ESTADO_FILL = {"OK": "C6EFCE", "INFO": "DDEBF7", "ALERTA": "FFEB9C", "ERROR": "FFC7CE"}
fino = Side(style="thin", color="808080")


def _f(bold=False, color=NEGRO, italic=False, size=10):
    return Font(name=FONT, bold=bold, color=color, italic=italic, size=size)


def _hdr(ws, fila, textos, col0=1):
    for i, t in enumerate(textos):
        c = ws.cell(fila, col0 + i, t)
        c.font, c.fill = _f(True, "FFFFFF"), HDR
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)


def _titulo(ws, titulo, sub):
    ws["A1"], ws["A2"] = titulo, sub
    ws["A1"].font, ws["A2"].font = _f(True, size=13), _f(italic=True, color="595959")


def _num(c, valor=None, formula=None, color=None, bold=False, fill=None, fmt=None):
    c.value = formula if formula is not None else valor
    c.number_format = fmt or NUM
    c.font = _f(bold, color or (NEGRO if formula is not None else AZUL))
    if fill:
        c.fill = fill


# ---------------------------------------------------------------- G.P.
SECCIONES = [("VENTAS", "Ventas Netas"), ("COSTO", "Costo de Ventas"), ("UB", "UTILIDAD BRUTA"),
             ("ADM", "Gastos Administrativos"), ("VTA", "Gastos de Venta"), ("OTROS_ING", "Otros Ingresos"), ("UOP", "UTILIDAD OPERATIVA"),
             ("ING_FIN", "Ingresos Financieros"), ("GAST_FIN", "Gastos Financieros"), ("DC", "Diferencia de Cambio Neto"),
             ("UAI", "UTILIDAD ANTES DE IMPUESTOS"), ("IR", "Impuesto a la Renta"), ("UN", "UTILIDAD NETA")]


def _hoja_gp(wb, r):
    from .resultados import seccion
    ws = wb.create_sheet("G.P. Combinado")
    a, p = r.actual, r.anterior
    emp = [e for e in C.ORDEN if e in a.gp_r.columns]
    _titulo(ws, "ESTADO DE GANANCIAS Y PERDIDAS COMBINADO",
            f"Acumulado a {a.mes:02d}/{a.anio} (soles). Suma de las empresas + eliminaciones del libro. Comparativo {p.anio} provisional.")
    cols = ["Concepto"] + emp + ["Suma empresas", "Eliminaciones", f"Combinado {a.anio}-{a.mes:02d}", f"Combinado {p.anio}-{p.mes:02d}"]
    _hdr(ws, 4, cols)
    cSUMA, cELIM, cCOMB, cANT = len(emp) + 2, len(emp) + 3, len(emp) + 4, len(emp) + 5
    ga = {k: row for k, row in a.gp_r.iterrows()}
    keys = sorted(set(ga) | set(p.gp_r.index))
    por_sec = {}
    for k in keys:
        va = ga.get(k)
        vp = p.gp_r["COMB"].get(k, 0)
        vals = [abs(va[e]) for e in emp] + [abs(va["ELIM"])] if va is not None else []
        if (max(vals, default=0) > 0.005) or abs(vp) > 0.005:
            por_sec.setdefault(seccion(k), []).append(k)
    fila = 5
    filas_tot = {}
    ranges = {}
    for cod, titulo in SECCIONES:
        if cod in ("UB", "UOP", "UAI", "UN"):
            formulas = {"UB": ["VENTAS", "COSTO"], "UOP": ["UB", "ADM", "VTA", "OTROS_ING"],
                        "UAI": ["UOP", "ING_FIN", "GAST_FIN", "DC"], "UN": ["UAI", "IR"]}[cod]
            ws.cell(fila, 1, titulo).font = _f(True)
            for ci in range(1, cANT + 1):
                ws.cell(fila, ci).fill = TOT
            for ci in range(2, cANT + 1):
                L_ = L(ci)
                _num(ws.cell(fila, ci), formula="=" + "+".join(f"{L_}{filas_tot[x]}" for x in formulas), bold=True, fill=TOT)
            filas_tot[cod] = fila
            fila += 2
            continue
        ws.cell(fila, 1, titulo).font = _f(True)
        ini = fila + 1
        if cod == "IR":
            ws.cell(fila + 1, 1, "Impuesto a la Renta (corriente + diferido)").font = _f()
            for i, e in enumerate(emp):
                _num(ws.cell(fila + 1, 2 + i), valor=-int(a.ir_r.get(e, 0)))
            _num(ws.cell(fila + 1, cSUMA), formula=f"=SUM(B{fila+1}:{L(cSUMA-1)}{fila+1})")
            _num(ws.cell(fila + 1, cELIM), valor=0.0)
            _num(ws.cell(fila + 1, cCOMB), formula=f"={L(cSUMA)}{fila+1}+{L(cELIM)}{fila+1}")
            _num(ws.cell(fila + 1, cANT), valor=-int(p.ir_r.sum()))
            ws.cell(fila, 2).value = None
            filas_tot["IR"] = fila + 1
            fila += 3
            continue
        for k in por_sec.get(cod, []):
            fila += 1
            ws.cell(fila, 1, "   " + str(r.etiquetas_gp.get(k, "-".join(k)))).font = _f()
            for i, e in enumerate(emp):
                _num(ws.cell(fila, 2 + i), valor=int(ga[k][e]) if k in ga else 0)
            _num(ws.cell(fila, cSUMA), formula=f"=SUM(B{fila}:{L(cSUMA-1)}{fila})")
            _num(ws.cell(fila, cELIM), valor=int(ga[k]["ELIM"]) if k in ga else 0)
            _num(ws.cell(fila, cCOMB), formula=f"={L(cSUMA)}{fila}+{L(cELIM)}{fila}")
            _num(ws.cell(fila, cANT), valor=int(p.gp_r["COMB"].get(k, 0)))
        fin = fila
        fila += 1
        ws.cell(fila, 1, f"Total {titulo}").font = _f(True)
        for ci in range(1, cANT + 1):
            ws.cell(fila, ci).fill = SUB
        for ci in range(2, cANT + 1):
            _num(ws.cell(fila, ci), formula=f"=SUM({L(ci)}{ini}:{L(ci)}{fin})" if fin >= ini else "=0", bold=True, fill=SUB)
        filas_tot[cod] = fila
        fila += 2
    ws.cell(fila, 1, "Nota: costos y gastos con signo negativo. El IR combinado es la suma de los IR individuales (no se recalcula sobre la utilidad combinada).").font = _f(italic=True, color="595959")
    ws.column_dimensions["A"].width = 52
    for ci in range(2, cANT + 1):
        ws.column_dimensions[L(ci)].width = 17
    ws.freeze_panes = "B5"
    ws.sheet_view.showGridLines = False
    return filas_tot


# ---------------------------------------------------------------- Anexo BG y B.G. (genericos)
def _g2_orden(mae):
    return sorted({(k[0], k[1]) for k in mae if k[2] == "000" and k[1] != "000"})


def anexo_bg(wb, bg_a, bg_p, et, mae, cab_a, cab_p=None, nombre="Anexo BG", titulo="ANEXO DEL BALANCE GENERAL"):
    """bg_a / bg_p: Series clave->valor (lado natural). bg_p None = solo acumulado al mes."""
    ws = wb.create_sheet(nombre)
    cols = [2] if bg_p is None else [2, 3]
    _titulo(ws, titulo, "Jerarquia por el separador ' - ' del concepto: lo anterior al guion es el rubro; lo posterior, el detalle.")
    _hdr(ws, 4, ["Concepto", cab_a] + ([cab_p] if bg_p is not None else []))
    A = dict(bg_a.items())
    Pp = dict(bg_p.items()) if bg_p is not None else {}
    fila, tot_g2 = 5, {}
    for g2 in _g2_orden(mae):
        ks = sorted(k for k in set(A) | set(Pp) if (k[0], k[1]) == g2 and (abs(A.get(k, 0.0)) > 0.005 or abs(Pp.get(k, 0.0)) > 0.005))
        if not ks:
            continue
        titulo_g2 = mae[(g2[0], g2[1], "000")]["Descripci\u00f3n Local"]
        ws.cell(fila, 1, str(titulo_g2).upper()).font = _f(True)
        for ci in [1] + cols:
            ws.cell(fila, ci).fill = SUB
        fila += 1
        filas = construir([(k, et.get(k, "-".join(k)), A.get(k, 0.0)) for k in ks])
        principales, por_rubro, rubro_fila = [], {}, None
        for f_ in filas:
            if f_["tipo"] == "rubro":
                rubro_fila = fila
                ws.cell(fila, 1, f_["texto"]).font = _f(True)
                principales.append(fila)
                fila += 1
                continue
            ws.cell(fila, 1, ("      " if f_["tipo"] == "detalle" else "   ") + f_["texto"]).font = _f()
            _num(ws.cell(fila, 2), valor=sum(A.get(k, 0.0) for k in f_["claves"]))
            if bg_p is not None:
                _num(ws.cell(fila, 3), valor=sum(Pp.get(k, 0.0) for k in f_["claves"]))
            if f_["tipo"] == "linea":
                principales.append(fila)
            else:
                por_rubro.setdefault(rubro_fila, []).append(fila)
            fila += 1
        for rf, dets in por_rubro.items():
            for ci in cols:
                _num(ws.cell(rf, ci), formula=f"=SUM({L(ci)}{dets[0]}:{L(ci)}{dets[-1]})", bold=True)
        ws.cell(fila, 1, f"Total {titulo_g2}").font = _f(True)
        for ci in [1] + cols:
            ws.cell(fila, ci).fill = TOT
        for ci in cols:
            _num(ws.cell(fila, ci), formula="=SUM(" + ",".join(f"{L(ci)}{x}" for x in principales) + ")", bold=True, fill=TOT)
        tot_g2[g2] = fila
        fila += 2
    ws.column_dimensions["A"].width = 62
    for ci in cols:
        ws.column_dimensions[L(ci)].width = 20
    ws.freeze_panes = "B5"
    ws.sheet_view.showGridLines = False
    return tot_g2


def hoja_bg(wb, tot_g2, mae, cab_a, cab_p, titulo, subtitulo, comparativo=True, fusion=None, posicion=0, nombre="B.G."):
    fusion = fusion or {}
    ws = wb.create_sheet(nombre, posicion)
    cols = [2, 3] if comparativo else [2]
    _titulo(ws, titulo, subtitulo)
    _hdr(ws, 4, ["Concepto", cab_a] + ([cab_p] if comparativo else []))
    fila, tot = 5, {}
    for g1, nom in (("100", "ACTIVO"), ("200", "PASIVO"), ("300", "PATRIMONIO NETO")):
        ws.cell(fila, 1, nom).font = _f(True)
        for ci in [1] + cols:
            ws.cell(fila, ci).fill = SUB
        fila += 1
        ini = fila
        for g2 in [g for g in tot_g2 if g[0] == g1 and g not in fusion]:
            ws.cell(fila, 1, "   " + str(mae[(g2[0], g2[1], "000")]["Descripci\u00f3n Local"])).font = _f()
            fuentes = [g2] + [o for o, d in fusion.items() if d == g2 and o in tot_g2]
            for ci in cols:
                _num(ws.cell(fila, ci), formula="=" + "+".join(f"'Anexo BG'!{L(ci)}{tot_g2[x]}" for x in fuentes), color=VERDE)
            fila += 1
        ws.cell(fila, 1, f"TOTAL {nom}").font = _f(True)
        for ci in [1] + cols:
            ws.cell(fila, ci).fill = TOT
        for ci in cols:
            _num(ws.cell(fila, ci), formula=f"=SUM({L(ci)}{ini}:{L(ci)}{fila-1})", bold=True, fill=TOT)
        tot[g1] = fila
        fila += 2
    ws.cell(fila, 1, "TOTAL PASIVO Y PATRIMONIO").font = _f(True)
    ws.cell(fila + 1, 1, "Control: activo - (pasivo + patrimonio)").font = _f(italic=True)
    for ci in cols:
        _num(ws.cell(fila, ci), formula=f"={L(ci)}{tot['200']}+{L(ci)}{tot['300']}", bold=True)
        _num(ws.cell(fila + 1, ci), formula=f"={L(ci)}{tot['100']}-{L(ci)}{fila}")
    ws.column_dimensions["A"].width = 52
    for ci in cols:
        ws.column_dimensions[L(ci)].width = 20
    ws.freeze_panes = "B5"
    ws.sheet_view.showGridLines = False


# ---------------------------------------------------------------- Eliminaciones / Validaciones / Reglas
def _hoja_elim(wb, r):
    ws = wb.create_sheet("Eliminaciones")
    a, p = r.actual, r.anterior
    _titulo(ws, "LIBRO DE ELIMINACIONES (OPERACIONES ENTRE RELACIONADAS)",
            "Insumo manual mensual. Compras/gastos con signo del reporte (debe); ventas en negativo (haber). Montos del libro con decimales.")
    _hdr(ws, 4, ["Lado", "Empresa", "Contraparte", "Cuenta", "Cuenta reclasificada", f"{a.anio}-{a.mes:02d}", f"{p.anio}-{p.mes:02d}"])
    lib = r.libro
    fila = 5
    if lib is not None and not lib.empty:
        for (lado, fila_src), g in lib.groupby(["lado", "fila"], sort=False):
            x = g.iloc[0]
            ma = g[(g.anio == a.anio) & (g.mes == a.mes)].monto.sum()
            mp = g[(g.anio == p.anio) & (g.mes == p.mes)].monto.sum()
            for ci, v in enumerate([lado, x.empresa, x.contraparte, x.cuenta, x.cuenta_rec], 1):
                ws.cell(fila, ci, v).font = _f()
            _num(ws.cell(fila, 6), valor=float(ma), fmt=NUM2)
            _num(ws.cell(fila, 7), valor=float(mp), fmt=NUM2)
            fila += 1
    ult = fila - 1
    fila += 1
    for et, crit in (("Total compras/gastos", "compra"), ("Total ventas", "venta")):
        ws.cell(fila, 1, et).font = _f(True)
        for ci in (6, 7):
            _num(ws.cell(fila, ci), formula=f'=SUMIF($A$5:$A${ult},"{crit}",{L(ci)}$5:{L(ci)}${ult})', bold=True, fmt=NUM2)
        fila += 1
    ws.cell(fila, 1, "Diferencia (debe ser 0)").font = _f(True)
    for ci in (6, 7):
        _num(ws.cell(fila, ci), formula=f"={L(ci)}{fila-2}+{L(ci)}{fila-1}", bold=True, fmt=NUM2)
    for ci, w in zip(range(1, 8), (10, 10, 40, 11, 20, 18, 18)):
        ws.column_dimensions[L(ci)].width = w
    ws.freeze_panes = "A5"


def _hoja_validaciones(wb, r):
    ws = wb.create_sheet("Validaciones")
    _titulo(ws, "VALIDACIONES", "OK = cuadra; INFO = tratamiento conocido; ALERTA = revisar; ERROR = no usar el reporte hasta corregir.")
    _hdr(ws, 4, ["Grupo", "Control", "Detalle", "Valor", "Estado"])
    fila = 5
    for v in r.validaciones:
        ws.cell(fila, 1, v["grupo"]).font = _f()
        ws.cell(fila, 2, v["check"]).font = _f()
        ws.cell(fila, 3, v["detalle"]).font = _f()
        if v["valor"] is not None:
            _num(ws.cell(fila, 4), valor=float(v["valor"]), fmt=NUM2)
        c = ws.cell(fila, 5, v["estado"])
        c.font = _f(True)
        c.fill = PatternFill("solid", fgColor=ESTADO_FILL.get(v["estado"], "FFFFFF"))
        c.alignment = Alignment(horizontal="center")
        fila += 1
    ult = fila - 1
    fila += 1
    for est in ("ERROR", "ALERTA", "INFO", "OK"):
        ws.cell(fila, 2, f"Cantidad {est}").font = _f(True)
        ws.cell(fila, 4, f'=COUNTIF($E$5:$E${ult},"{est}")').font = _f()
        fila += 1
    for col, w in zip("ABCDE", (14, 62, 78, 18, 10)):
        ws.column_dimensions[col].width = w
    ws.freeze_panes = "A5"


def _hoja_reglas(wb, r):
    ws = wb.create_sheet("Reglas")
    _titulo(ws, "REGLAS Y SUPUESTOS APLICADOS", "Todo lo que no sale de la DATA ni de los maestros esta aqui. Colores: azul = cifra del motor; negro = formula; verde = enlace entre hojas.")
    filas = [("IR enero-noviembre", f"{C.IR_TASA:.1%} x utilidad antes de impuestos, en memoria sobre la cuenta {C.CTA_IR_PASIVO}; 0 si hay perdida; se respetan asientos {C.PREFIJO_IR_RESULTADOS}xxxx si ya estan en la DATA."),
             ("IR diciembre", "Asiento real: suma de las cuentas 88 (corriente + diferido) de cada empresa."),
             ("IR combinado", "Suma de los IR individuales; no se recalcula sobre la utilidad combinada."),
             ("Saldo inverso", "En el combinado se aplica sobre los saldos sumados (compensa creditos y deudas del mismo tributo entre empresas)."),
             ("CxC / CxP vinculadas", f"Se netean los saldos cruzados {C.CTAS_CXC_VINC} / {C.CTAS_CXP_VINC}. El residuo, por moneda, va a '{C.AJUSTE_COMBINACION['etiqueta']}' (activo si es por cobrar, pasivo si es por pagar)."),
             ("Dividendos por cobrar", C.NOTA_DIVIDENDOS),
             ("Eliminaciones de resultados", "Se toman del libro: compras/gastos por su cuenta reclasificada, ventas por su cuenta de ingreso. El libro es insumo manual."),
             ("Periodo comparativo", "Solo mismo mes del ano anterior. El libro del ano anterior se aplica tal cual (ajustes forzados, provisional hasta el cierre de octubre)."),
             ("Moneda", "Soles. El combinado en dolares no se presenta por ahora.")]
    for rg in (r.reglas or []):
        filas.append((f"Presentacion [{rg['empresa']}] {rg['tipo']}", f"{rg['origen']}" + (f" contra {rg['contra']}" if rg['contra'] else "") + (f" -> {rg['destino']}" if rg['destino'] else "") + f". {rg['nota']}"))
    for rg in C.ELIM_REGLAS:
        filas.append((f"Cuenta {rg['prefijo']}", f"{rg['tratamiento']}; umbral {rg['umbral']:,.0f}. {rg['nota']}"))
    _hdr(ws, 4, ["Regla", "Descripcion"])
    for i, (a, b) in enumerate(filas, 5):
        ws.cell(i, 1, a).font = _f(True)
        c = ws.cell(i, 2, b)
        c.font = _f()
        c.alignment = Alignment(wrap_text=True, vertical="top")
    ws.column_dimensions["A"].width = 38
    ws.column_dimensions["B"].width = 120


def escribir(r, ruta):
    wb = Workbook()
    wb.remove(wb.active)
    _hoja_gp(wb, r)
    a, p = r.actual, r.anterior
    cab_a, cab_p = f"{a.anio}-{a.mes:02d}", f"{p.anio}-{p.mes:02d}"
    tot_g2 = anexo_bg(wb, a.bg_r, p.bg_r, r.etiquetas_bg, r.maestro_bg, cab_a, cab_p, titulo="ANEXO DEL BALANCE GENERAL COMBINADO")
    hoja_bg(wb, tot_g2, r.maestro_bg, cab_a, cab_p, "ESTADO DE SITUACION FINANCIERA COMBINADO",
            f"Al {a.mes:02d}/{a.anio} (soles). Suma de las empresas, compensacion de tributos a nivel combinado y eliminacion de relacionadas.",
            comparativo=True, fusion=C.FUSION_G2_COMBINADO, nombre="B.G. Combinado")
    _hoja_elim(wb, r)
    _hoja_validaciones(wb, r)
    _hoja_reglas(wb, r)
    wb._sheets = [wb["B.G. Combinado"], wb["G.P. Combinado"], wb["Anexo BG"], wb["Eliminaciones"], wb["Validaciones"], wb["Reglas"]]
    wb.calculation.fullCalcOnLoad = True      # Excel recalcula las formulas al abrir
    wb.save(ruta)
    return ruta
