"""Excel del reporte individual, con el formato del modelo (B.G. y G.P. a 4 periodos con %, Líneas función, anexos, validaciones).
Soles enteros. Los renglones de los estados enlazan con los anexos (verde); totales y porcentajes son fórmulas."""
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter as L

from .individual import CORRIENTE, NO_CORRIENTE, NOMBRE_G2, PATRIMONIO, MESES, fecha_fin
from .jerarquia import construir
from .lineas_negocio import CONCEPTOS
from .resultados import seccion

FONT = "Arial"
NUM = '#,##0;(#,##0);"-"'
PCT = '0.0%;(0.0%);"-"'
AZUL_HDR = PatternFill("solid", fgColor="1F3864")
CELESTE = PatternFill("solid", fgColor="DDEBF7")
GRIS = PatternFill("solid", fgColor="F2F2F2")
VERDE = "008000"
FINO = Side(style="thin", color="808080")
ESTADO_FILL = {"OK": "C6EFCE", "INFO": "DDEBF7", "ALERTA": "FFEB9C", "ERROR": "FFC7CE"}

SECCIONES = [("VENTAS", "VENTAS NETAS", "Ventas Netas"), ("COSTO", "COSTO DE VENTAS", "Costo de Ventas"),
             ("ADM", "GASTOS ADMINISTRATIVOS", "Gastos Administrativos"), ("VTA", "GASTOS DE VENTA", "Gastos de Venta"),
             ("OTROS_ING", "OTROS INGRESOS", "Otros Ingresos"), ("ING_FIN", "INGRESOS FINANCIEROS", "Ingresos Financieros"),
             ("GAST_FIN", "GASTOS FINANCIEROS", "Gastos Financieros"), ("DC", "DIFERENCIA DE CAMBIO NETO", "Diferencia de Cambio Neto")]


def _f(b=False, c="000000", i=False, s=10):
    return Font(name=FONT, bold=b, color=c, italic=i, size=s)


def _titulo(ws, rep, subtitulo, linea3):
    ws["B1"], ws["B2"], ws["B3"] = rep.nombre, subtitulo, linea3
    ws["B1"].font, ws["B2"].font, ws["B3"].font = _f(True, s=13), _f(True, s=11), _f(i=True, c="595959")
    ws.sheet_view.showGridLines = False


def _encabezado(ws, fila, celdas):
    for col, txt in celdas:
        c = ws.cell(fila, col, txt)
        c.font, c.fill = _f(True, "FFFFFF"), AZUL_HDR
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    ws.row_dimensions[fila].height = 34


def _banda(ws, fila, c1, c2, fill):
    for c in range(c1, c2 + 1):
        ws.cell(fila, c).fill = fill


def _valor(c, v, color="000000", bold=False, fmt=NUM):
    c.value = v
    c.number_format = fmt
    c.font = _f(bold, color)


def _total(ws, fila, c1, c2, borde=True):
    for c in range(c1, c2 + 1):
        x = ws.cell(fila, c)
        x.fill = GRIS
        x.font = _f(True)
        if borde:
            x.border = Border(top=FINO)


# ---------------------------------------------------------------- Anexo BG (N periodos)
def _anexo_bg(wb, rep):
    ws = wb.create_sheet("Anexo BG")
    _titulo(ws, rep, "Anexo - Detalle del Estado de Situación Financiera", "Expresado en soles (S/)")
    cols = rep.bg_cols
    n = len(cols)
    _encabezado(ws, 5, [(3 + i, c["etiqueta"]) for i, c in enumerate(cols)])
    fila = 6
    tot_g2, fila_clave = {}, {}
    A = [c["bg"] for c in cols]
    for g2 in sorted({(k[0], k[1]) for k in rep.mae if k[2] == "000" and k[1] != "000"}):
        ks = sorted(k for k in set().union(*[set(d) for d in A]) if (k[0], k[1]) == g2 and any(d.get(k, 0) for d in A))
        if not ks:
            continue
        titulo = str(rep.mae[(g2[0], g2[1], "000")]["Descripci\u00f3n Local"]).upper()
        pre = {"100": "ACTIVO", "200": "PASIVO", "300": "PATRIMONIO"}[g2[0]]
        ws.cell(fila, 2, f"{pre} - {titulo}").font = _f(True)
        _banda(ws, fila, 2, 2 + n, CELESTE)
        fila += 1
        principales, por_rubro, rubro_fila = [], {}, None
        for f_ in construir([(k, rep.et_bg.get(k, "-".join(k)), 0.0) for k in ks]):
            if f_["tipo"] == "rubro":
                rubro_fila = fila
                ws.cell(fila, 2, f_["texto"]).font = _f(True)
                principales.append(fila)
                fila += 1
                continue
            ws.cell(fila, 2, ("      " if f_["tipo"] == "detalle" else "") + f_["texto"]).font = _f()
            for i, d in enumerate(A):
                _valor(ws.cell(fila, 3 + i), sum(d.get(k, 0) for k in f_["claves"]))
            for k in f_["claves"]:
                fila_clave[k] = fila
            (principales if f_["tipo"] == "linea" else por_rubro.setdefault(rubro_fila, [])).append(fila)
            fila += 1
        for rf, dets in por_rubro.items():
            for i in range(n):
                _valor(ws.cell(rf, 3 + i), f"=SUM({L(3 + i)}{dets[0]}:{L(3 + i)}{dets[-1]})", bold=True)
        ws.cell(fila, 2, f"Total {titulo}")
        for i in range(n):
            _valor(ws.cell(fila, 3 + i), "=SUM(" + ",".join(f"{L(3 + i)}{x}" for x in principales) + ")", bold=True)
        _total(ws, fila, 2, 2 + n)
        tot_g2[g2] = fila
        fila += 2
    ws.column_dimensions["A"].width = 2
    ws.column_dimensions["B"].width = 62
    for i in range(n):
        ws.column_dimensions[L(3 + i)].width = 17
    ws.freeze_panes = "C6"
    return tot_g2, fila_clave


# ---------------------------------------------------------------- B.G.
def _hoja_bg(wb, rep, tot_g2, fila_clave):
    ws = wb.create_sheet("B.G.")
    cols = rep.bg_cols
    n = len(cols)
    _titulo(ws, rep, "Estado de Situación Financiera", f"Al {fecha_fin(rep.anio, rep.mes)} - Expresado en soles (S/)")
    celdas = []
    for i, c in enumerate(cols):
        celdas += [(3 + 2 * i, c["etiqueta"]), (4 + 2 * i, "%")]
    _encabezado(ws, 5, celdas)
    ultima = 2 + 2 * n
    fila = 6
    pct, filas = [], {}

    def ref(i, row):
        return f"='Anexo BG'!{L(3 + i)}{row}"

    def hdr(texto):
        nonlocal fila
        ws.cell(fila, 2, texto).font = _f(True)
        _banda(ws, fila, 2, ultima, CELESTE)
        fila += 1

    def linea_g2(g2, base):
        nonlocal fila
        ws.cell(fila, 2, NOMBRE_G2.get(g2, g2[1])).font = _f()
        for i in range(n):
            _valor(ws.cell(fila, 3 + 2 * i), ref(i, tot_g2[g2]), VERDE)
            pct.append((fila, 4 + 2 * i, 3 + 2 * i, base))
        fila += 1

    def total(texto, formula_por_col, base, clave):
        nonlocal fila
        ws.cell(fila, 2, texto)
        for i in range(n):
            c = L(3 + 2 * i)
            _valor(ws.cell(fila, 3 + 2 * i), formula_por_col(c), bold=True)
            pct.append((fila, 4 + 2 * i, 3 + 2 * i, base))
        _total(ws, fila, 2, ultima)
        filas[clave] = fila
        fila += 1

    def bloque(g1, titulo_c, titulo_nc, base, clave):
        hdr(titulo_c)
        ini = fila
        for g2 in CORRIENTE[g1]:
            if g2 in tot_g2:
                linea_g2(g2, base)
        fin = fila - 1
        total("Total " + titulo_c.title().replace("Activo", "Activo").replace(" De ", " de "), lambda c: f"=SUM({c}{ini}:{c}{fin})" if fin >= ini else "=0", base, clave + "C")
        hdr(titulo_nc)
        ini = fila
        for g2 in NO_CORRIENTE[g1]:
            if g2 in tot_g2:
                linea_g2(g2, base)
        fin = fila - 1
        total("Total " + titulo_nc.title(), lambda c: f"=SUM({c}{ini}:{c}{fin})" if fin >= ini else "=0", base, clave + "N")

    hdr("ACTIVO")
    bloque("100", "ACTIVO CORRIENTE", "ACTIVO NO CORRIENTE", "ACT", "A")
    total("TOTAL ACTIVO", lambda c: f"={c}{filas['AC']}+{c}{filas['AN']}", "ACT", "ACT")
    fila += 1
    hdr("PASIVO Y PATRIMONIO")
    bloque("200", "PASIVO CORRIENTE", "PASIVO NO CORRIENTE", "PYP", "P")
    total("TOTAL PASIVO", lambda c: f"={c}{filas['PC']}+{c}{filas['PN']}", "PYP", "PAS")
    hdr("PATRIMONIO")
    ini = fila
    for nombre, claves in PATRIMONIO:
        ws.cell(fila, 2, nombre).font = _f()
        for i in range(n):
            rows = [fila_clave[k] for k in claves if k in fila_clave]
            _valor(ws.cell(fila, 3 + 2 * i), ("=" + "+".join(f"'Anexo BG'!{L(3 + i)}{r}" for r in rows)) if rows else 0, VERDE if rows else "000000")
            pct.append((fila, 4 + 2 * i, 3 + 2 * i, "PYP"))
        fila += 1
    fin = fila - 1
    total("TOTAL PATRIMONIO", lambda c: f"=SUM({c}{ini}:{c}{fin})", "PYP", "PAT")
    total("TOTAL PASIVO Y PATRIMONIO", lambda c: f"={c}{filas['PAS']}+{c}{filas['PAT']}", "PYP", "PYP")
    ws.cell(fila, 2, "Control: Pasivo y Patrimonio - Activo").font = _f(i=True)
    for i in range(n):
        c = L(3 + 2 * i)
        _valor(ws.cell(fila, 3 + 2 * i), f"={c}{filas['PYP']}-{c}{filas['ACT']}")
    for r, pc, vc, base in pct:
        ws.cell(r, pc).value = f"=IFERROR({L(vc)}{r}/{L(vc)}${filas[base]},0)"
        ws.cell(r, pc).number_format = PCT
        ws.cell(r, pc).font = _f(b=ws.cell(r, vc).font.b)
        if ws.cell(r, vc).fill.fgColor.rgb == "00F2F2F2":
            ws.cell(r, pc).fill = GRIS
    ws.column_dimensions["A"].width = 2
    ws.column_dimensions["B"].width = 56
    for i in range(n):
        ws.column_dimensions[L(3 + 2 * i)].width = 16
        ws.column_dimensions[L(4 + 2 * i)].width = 8
    ws.freeze_panes = "C6"


# ---------------------------------------------------------------- Anexo GP (N columnas)
def _anexo_gp(wb, rep):
    ws = wb.create_sheet("Anexo GP")
    _titulo(ws, rep, "Anexo - Detalle del Estado de Resultados", "Expresado en soles (S/)")
    cols = rep.gp_cols
    n = len(cols)
    _encabezado(ws, 5, [(3 + i, c["etiqueta"]) for i, c in enumerate(cols)])
    fila, tot = 6, {}
    for cod, titulo, _ in SECCIONES:
        ks = sorted(k for k in set().union(*[set(c["lineas"]) for c in cols]) if seccion(k) == cod and any(c["lineas"].get(k, 0) for c in cols))
        ws.cell(fila, 2, titulo).font = _f(True)
        _banda(ws, fila, 2, 2 + n, CELESTE)
        fila += 1
        ini = fila
        for k in ks:
            ws.cell(fila, 2, str(rep.et_gp.get(k, "-".join(k)))).font = _f()
            for i, c in enumerate(cols):
                _valor(ws.cell(fila, 3 + i), c["lineas"].get(k, 0))
            fila += 1
        ws.cell(fila, 2, "Total " + titulo.capitalize())
        for i in range(n):
            _valor(ws.cell(fila, 3 + i), f"=SUM({L(3 + i)}{ini}:{L(3 + i)}{fila - 1})" if ks else 0, bold=True)
        _total(ws, fila, 2, 2 + n)
        tot[cod] = fila
        fila += 2
    ws.column_dimensions["A"].width = 2
    ws.column_dimensions["B"].width = 62
    for i in range(n):
        ws.column_dimensions[L(3 + i)].width = 17
    ws.freeze_panes = "C6"
    return tot


# ---------------------------------------------------------------- G.P.
def _hoja_gp(wb, rep, tot):
    ws = wb.create_sheet("G.P.")
    cols = rep.gp_cols
    n = len(cols)
    _titulo(ws, rep, "Estado de Resultados por Función", f"Del 01 de enero al {fecha_fin(rep.anio, rep.mes)} - Expresado en soles (S/)")
    celdas = []
    for i, c in enumerate(cols):
        celdas += [(3 + 2 * i, c["etiqueta"]), (4 + 2 * i, "%")]
    _encabezado(ws, 5, celdas)
    ultima = 2 + 2 * n
    orden = [("VENTAS", "Ventas Netas"), ("COSTO", "Costo de Ventas"), ("UB", "UTILIDAD BRUTA", ["VENTAS", "COSTO"]),
             ("ADM", "Gastos de Administración"), ("VTA", "Gastos de Ventas"), ("OTROS_ING", "Otros Ingresos"),
             ("UOP", "UTILIDAD OPERATIVA", ["UB", "ADM", "VTA", "OTROS_ING"]), ("ING_FIN", "Ingresos Financieros"),
             ("GAST_FIN", "Gastos Financieros"), ("DC", "Diferencia de Cambio Neto"),
             ("UAI", "UTILIDAD ANTES DE IMPUESTO A LA RENTA", ["UOP", "ING_FIN", "GAST_FIN", "DC"]), ("IR", "Impuesto a la Renta"),
             ("UN", "UTILIDAD NETA", ["UAI", "IR"])]
    pos = {}
    fila = 6
    for item in orden:
        cod, nombre = item[0], item[1]
        calc = len(item) == 3
        ws.cell(fila, 2, nombre).font = _f(calc)
        for i, c in enumerate(cols):
            col = 3 + 2 * i
            if calc:
                _valor(ws.cell(fila, col), "=" + "+".join(f"{L(col)}{pos[x]}" for x in item[2]), bold=True)
            elif cod == "IR":
                _valor(ws.cell(fila, col), -int(c["ir"]))
            else:
                _valor(ws.cell(fila, col), f"='Anexo GP'!{L(3 + i)}{tot[cod]}", VERDE)
            ws.cell(fila, col + 1).value = f"=IFERROR({L(col)}{fila}/{L(col)}$6,0)"
            ws.cell(fila, col + 1).number_format = PCT
            ws.cell(fila, col + 1).font = _f(calc)
        if calc:
            _total(ws, fila, 2, ultima)
        pos[cod] = fila
        fila += 1
    ws.column_dimensions["A"].width = 2
    ws.column_dimensions["B"].width = 56
    for i in range(n):
        ws.column_dimensions[L(3 + 2 * i)].width = 16
        ws.column_dimensions[L(4 + 2 * i)].width = 8
    ws.freeze_panes = "C6"


# ---------------------------------------------------------------- Líneas función
def _hoja_lineas(wb, rep):
    ws = wb.create_sheet("Líneas función")
    nombres, mat = rep.lineas["nombres"], rep.lineas["mat"]
    n = len(nombres)
    _titulo(ws, rep, "Estado de Resultados por Línea de Negocio (por función)", f"Del 01 de enero al {fecha_fin(rep.anio, rep.mes)} - S/")
    _encabezado(ws, 5, [(3 + i, x.upper()) for i, x in enumerate(nombres)] + [(3 + n, "TOTAL")])
    calc = {"UTILIDAD BRUTA": ["Ventas Netas", "Costo de Ventas"],
            "UTILIDAD OPERATIVA": ["UTILIDAD BRUTA", "Gastos de Administración", "Gastos de Ventas", "Otros Ingresos"],
            "UTILIDAD ANTES DE IMPUESTO A LA RENTA": ["UTILIDAD OPERATIVA", "Ingresos Financieros", "Gastos Financieros", "Diferencia de Cambio Neto"],
            "UTILIDAD NETA": ["UTILIDAD ANTES DE IMPUESTO A LA RENTA", "Impuesto a la Renta"]}
    fila_de = {}
    fila = 6
    for conc in CONCEPTOS:
        fila_de[conc] = fila
        ws.cell(fila, 2, conc).font = _f(conc in calc)
        for i in range(n):
            col = 3 + i
            if conc in calc:
                _valor(ws.cell(fila, col), "=" + "+".join(f"{L(col)}{fila_de[x]}" for x in calc[conc]), bold=True)
            else:
                _valor(ws.cell(fila, col), mat[conc][i])
        _valor(ws.cell(fila, 3 + n), f"=SUM(C{fila}:{L(2 + n)}{fila})", bold=conc in calc)
        if conc in calc:
            _total(ws, fila, 2, 3 + n)
        fila += 1
    ws.cell(fila, 2, "Rentabilidad neta sobre ventas").font = _f(i=True)
    for i in range(n + 1):
        c = L(3 + i)
        ws.cell(fila, 3 + i).value = f"=IFERROR({c}{fila_de['UTILIDAD NETA']}/{c}{fila_de['Ventas Netas']},0)"
        ws.cell(fila, 3 + i).number_format = PCT
        ws.cell(fila, 3 + i).font = _f(i=True)
    ws.cell(fila + 2, 2, "Criterio: ventas y costo de ventas según el archivo de líneas de negocio; gastos, otros ingresos, financieros y diferencia de cambio "
                          "proporcional a las ventas; impuesto a la renta proporcional a la utilidad antes de impuestos.").font = _f(i=True, c="595959")
    ws.column_dimensions["A"].width = 2
    ws.column_dimensions["B"].width = 52
    for i in range(n + 1):
        ws.column_dimensions[L(3 + i)].width = 17
    ws.freeze_panes = "C6"


# ---------------------------------------------------------------- Validaciones
def _hoja_validaciones(wb, rep):
    ws = wb.create_sheet("Validaciones")
    _titulo(ws, rep, "Validaciones del proceso", "OK = sin observaciones | INFO = tratamiento conocido | ALERTA = revisar | ERROR = no emitir")
    _encabezado(ws, 5, [(2, "Validación"), (3, "Detalle"), (4, "Estado")])
    fila = 6
    orden = {"ERROR": 0, "ALERTA": 1, "INFO": 2, "OK": 3}
    for v in sorted(rep.validaciones, key=lambda x: orden.get(x["estado"], 9)):
        det = v["detalle"]
        if v.get("valor") is not None and not isinstance(v["valor"], str):
            det = f"{det} | valor: {v['valor']:,.2f}" if det else f"valor: {v['valor']:,.2f}"
        ws.cell(fila, 2, v["check"]).font = _f()
        ws.cell(fila, 3, det).font = _f()
        e = ws.cell(fila, 4, v["estado"])
        e.font = _f(True)
        e.fill = PatternFill("solid", fgColor=ESTADO_FILL.get(v["estado"], "FFFFFF"))
        e.alignment = Alignment(horizontal="center")
        fila += 1
    ws.column_dimensions["A"].width = 2
    ws.column_dimensions["B"].width = 66
    ws.column_dimensions["C"].width = 90
    ws.column_dimensions["D"].width = 11
    ws.freeze_panes = "B6"


def escribir_individual(rep, destino):
    """destino: ruta o archivo en memoria."""
    wb = Workbook()
    wb.remove(wb.active)
    tot_g2, fila_clave = _anexo_bg(wb, rep)
    _hoja_bg(wb, rep, tot_g2, fila_clave)
    tot_gp = _anexo_gp(wb, rep)
    _hoja_gp(wb, rep, tot_gp)
    orden = ["B.G.", "G.P."]
    if rep.lineas:
        _hoja_lineas(wb, rep)
        orden.append("Líneas función")
    _hoja_validaciones(wb, rep)
    orden += ["Anexo GP", "Anexo BG", "Validaciones"]
    wb._sheets = [wb[n] for n in orden]
    wb.calculation.fullCalcOnLoad = True
    wb.save(destino)
    return destino
