"""Reportes para Bancos (soles): B.G., G.P. por funcion y sus anexos. Individual y combinado.
Modalidades: 'acumulado' (solo al mes) y 'comparativo' (mes actual vs mismo mes del ano anterior)."""
import os
from dataclasses import dataclass
from openpyxl import Workbook
from openpyxl.utils import get_column_letter as L

from . import config as C
from .empresa import Contexto, estado_empresa
from .resultados import seccion
from .excel import (_f, _num, _hdr, _titulo, SUB, TOT, VERDE, anexo_bg, hoja_bg)

LEGAL = {v: k for k, v in C.NOMBRES_VENDEDOR.items()}
SECCIONES_LINEAS = [("VENTAS", "Ventas Netas"), ("COSTO", "Costo de Ventas"), ("ADM", "Gastos Administrativos"),
                    ("VTA", "Gastos de Venta"), ("OTROS_ING", "Otros Ingresos"), ("ING_FIN", "Ingresos Financieros"),
                    ("GAST_FIN", "Gastos Financieros"), ("DC", "Diferencia de Cambio Neto")]


@dataclass
class EstadoBanco:
    entidad: str
    nombre: str
    anio: int
    mes: int
    gp_a: dict
    ir_a: float
    bg_a: object
    gp_p: dict = None
    ir_p: float = 0.0
    bg_p: object = None
    et_gp: dict = None
    et_bg: dict = None
    mae: dict = None
    fusion: dict = None
    es_combinado: bool = False


def estado_banco_desde_individual(rep):
    """EstadoBanco (soles enteros) a partir del reporte individual: acumulado actual y mismo mes del ano anterior."""
    return EstadoBanco(rep.emp, rep.nombre, rep.anio, rep.mes, rep.gp_cols[2]["lineas"], rep.gp_cols[2]["ir"], rep.bg_cols[0]["bg"],
                       rep.gp_cols[3]["lineas"] or None, rep.gp_cols[3]["ir"], rep.bg_cols[3]["bg"] or None,
                       rep.et_gp, rep.et_bg, rep.mae, {})


def estado_banco_empresa(df, ctx, emp, anio, mes):
    from .individual import construir
    return estado_banco_desde_individual(construir(df, ctx, emp, anio, mes))


def estado_banco_combinado(r):
    a, p = r.actual, r.anterior
    return EstadoBanco("COMBINADO", "GRUPO - BALANCE COMBINADO", a.anio, a.mes, dict(a.gp_r["COMB"].items()), int(a.ir_r.sum()), a.bg_r,
                       dict(p.gp_r["COMB"].items()), int(p.ir_r.sum()), p.bg_r, r.etiquetas_gp, r.etiquetas_bg, r.maestro_bg,
                       C.FUSION_G2_COMBINADO, True)


def _anexo_gp(wb, e, comparativo):
    ws = wb.create_sheet("Anexo GP")
    cols = [2, 3] if comparativo else [2]
    cab_a, cab_p = f"{e.anio}-{e.mes:02d}", f"{e.anio-1}-{e.mes:02d}"
    _titulo(ws, "ANEXO DEL ESTADO DE RESULTADOS POR FUNCION", "Detalle por linea del maestro. Costos y gastos con signo negativo.")
    _hdr(ws, 4, ["Concepto", cab_a] + ([cab_p] if comparativo else []))
    por = {}
    keys = set(e.gp_a) | (set(e.gp_p) if comparativo and e.gp_p else set())
    for k in sorted(keys):
        va, vp = e.gp_a.get(k, 0.0), (e.gp_p or {}).get(k, 0.0) if comparativo else 0.0
        if abs(va) > 0.005 or abs(vp) > 0.005:
            por.setdefault(seccion(k), []).append(k)
    fila, tot = 5, {}
    for cod, nom in SECCIONES_LINEAS:
        ws.cell(fila, 1, nom).font = _f(True)
        for ci in [1] + cols:
            ws.cell(fila, ci).fill = SUB
        ini = fila + 1
        for k in por.get(cod, []):
            fila += 1
            ws.cell(fila, 1, "   " + str(e.et_gp.get(k, "-".join(k)))).font = _f()
            _num(ws.cell(fila, 2), valor=float(e.gp_a.get(k, 0.0)))
            if comparativo:
                _num(ws.cell(fila, 3), valor=float((e.gp_p or {}).get(k, 0.0)))
        fin = fila
        fila += 1
        ws.cell(fila, 1, f"Total {nom}").font = _f(True)
        for ci in [1] + cols:
            ws.cell(fila, ci).fill = TOT
        for ci in cols:
            _num(ws.cell(fila, ci), formula=f"=SUM({L(ci)}{ini}:{L(ci)}{fin})" if fin >= ini else "=0", bold=True, fill=TOT)
        tot[cod] = fila
        fila += 2
    ws.cell(fila, 1, "Impuesto a la Renta").font = _f(True)
    _num(ws.cell(fila, 2), valor=-float(e.ir_a))
    if comparativo:
        _num(ws.cell(fila, 3), valor=-float(e.ir_p))
    tot["IR"] = fila
    ws.column_dimensions["A"].width = 62
    for ci in cols:
        ws.column_dimensions[L(ci)].width = 20
    ws.freeze_panes = "B5"
    ws.sheet_view.showGridLines = False
    return tot


def _hoja_gp(wb, e, tot, comparativo):
    ws = wb.create_sheet("G.P.", 1)
    cols = [2, 3] if comparativo else [2]
    cab_a, cab_p = f"{e.anio}-{e.mes:02d}", f"{e.anio-1}-{e.mes:02d}"
    _titulo(ws, f"ESTADO DE RESULTADOS POR FUNCION - {e.nombre}", f"Acumulado a {e.mes:02d}/{e.anio} (soles)" + (f" vs {e.mes:02d}/{e.anio-1}" if comparativo else ""))
    _hdr(ws, 4, ["Concepto", cab_a] + ([cab_p] if comparativo else []))
    orden = [("VENTAS", "Ventas Netas", "link"), ("COSTO", "Costo de Ventas", "link"), ("UB", "UTILIDAD BRUTA", ["VENTAS", "COSTO"]),
             ("ADM", "Gastos Administrativos", "link"), ("VTA", "Gastos de Venta", "link"), ("OTROS_ING", "Otros Ingresos", "link"),
             ("UOP", "UTILIDAD OPERATIVA", ["UB", "ADM", "VTA", "OTROS_ING"]), ("ING_FIN", "Ingresos Financieros", "link"),
             ("GAST_FIN", "Gastos Financieros", "link"), ("DC", "Diferencia de Cambio Neto", "link"),
             ("UAI", "UTILIDAD ANTES DE IMPUESTOS", ["UOP", "ING_FIN", "GAST_FIN", "DC"]), ("IR", "Impuesto a la Renta", "link"),
             ("UN", "UTILIDAD NETA", ["UAI", "IR"])]
    fila, pos = 5, {}
    for cod, nom, how in orden:
        es_total = how != "link"
        ws.cell(fila, 1, nom).font = _f(es_total)
        for ci in cols:
            if es_total:
                _num(ws.cell(fila, ci), formula="=" + "+".join(f"{L(ci)}{pos[x]}" for x in how), bold=True, fill=TOT)
                ws.cell(fila, 1).fill = TOT
            else:
                _num(ws.cell(fila, ci), formula=f"='Anexo GP'!{L(ci)}{tot[cod]}", color=VERDE)
        pos[cod] = fila
        fila += 2 if cod in ("COSTO", "OTROS_ING", "DC") else 1
    ws.cell(fila + 1, 1, "Nota: costos y gastos con signo negativo." + (" El IR combinado es la suma de los IR individuales." if e.es_combinado else "")).font = _f(italic=True, color="595959")
    ws.column_dimensions["A"].width = 46
    for ci in cols:
        ws.column_dimensions[L(ci)].width = 20
    ws.freeze_panes = "B5"
    ws.sheet_view.showGridLines = False


def escribir_banco(e, ruta, modalidad):
    comparativo = modalidad == "comparativo" and e.bg_p is not None and e.gp_p is not None
    wb = Workbook()
    wb.remove(wb.active)
    cab_a, cab_p = f"{e.anio}-{e.mes:02d}", f"{e.anio-1}-{e.mes:02d}"
    tot_g2 = anexo_bg(wb, e.bg_a, e.bg_p if comparativo else None, e.et_bg, e.mae, cab_a, cab_p, titulo=f"ANEXO DEL BALANCE GENERAL - {e.nombre}")
    hoja_bg(wb, tot_g2, e.mae, cab_a, cab_p, f"ESTADO DE SITUACION FINANCIERA - {e.nombre}",
            f"Al {e.mes:02d}/{e.anio} (soles)" + (f" vs {e.mes:02d}/{e.anio-1}" if comparativo else ""), comparativo=comparativo, fusion=e.fusion or {})
    tot_gp = _anexo_gp(wb, e, comparativo)
    _hoja_gp(wb, e, tot_gp, comparativo)
    wb._sheets = [wb["B.G."], wb["G.P."], wb["Anexo BG"], wb["Anexo GP"]]
    if isinstance(ruta, (str, os.PathLike)):
        os.makedirs(os.path.dirname(ruta) or ".", exist_ok=True)
    wb.calculation.fullCalcOnLoad = True      # Excel recalcula las formulas al abrir
    wb.save(ruta)
    return ruta


def generar_bancos(df, maestros, libro, anio, mes, carpeta, entidades=None, modalidades=("acumulado", "comparativo"), combinado=None):
    """Genera los reportes para bancos. Devuelve la lista de archivos."""
    from .combinado import combinar
    ctx = Contexto.crear(maestros)
    entidades = [x.upper() for x in (entidades or C.ORDEN + ["COMBINADO"])]
    archivos = []
    for ent in entidades:
        if ent == "COMBINADO":
            r = combinado or combinar(df, maestros, libro, anio, mes)
            e = estado_banco_combinado(r)
        else:
            e = estado_banco_empresa(df, ctx, ent, anio, mes)
        for mod in modalidades:
            archivos.append(escribir_banco(e, os.path.join(carpeta, f"Banco_{ent}_{anio}_{mes:02d}_{mod}.xlsx"), mod))
    return archivos
