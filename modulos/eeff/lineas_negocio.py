"""Lineas de negocio (Archivo 3): ventas y costo de ventas por linea, acumulados al mes, para IS, RS y TS.
Hoja por empresa (nombre = sigla). Fila 1: nombres de linea (+ columna TOTAL, que se ignora); filas 'Ventas Netas' y 'Costo de Ventas'.
Los demas conceptos del G.P. se reparten con el metodo del mayor resto: gastos, otros ingresos, financieros y diferencia de cambio
segun la participacion en ventas; el IR segun la participacion en la utilidad antes de impuestos."""
import io
from dataclasses import dataclass, field

import openpyxl

from .redondeo import repartir, rnd


@dataclass
class LineasEmpresa:
    emp: str
    nombres: list
    ventas: list      # enteros, signo de reporte (+)
    costo: list       # enteros, signo de reporte (-)


def leer_lineas(contenido):
    """contenido: bytes o ruta. Devuelve {sigla: LineasEmpresa}."""
    src = io.BytesIO(contenido) if isinstance(contenido, (bytes, bytearray)) else contenido
    wb = openpyxl.load_workbook(src, data_only=True)
    out = {}
    for ws in wb.worksheets:
        cols = [c for c in range(2, ws.max_column + 1)
                if ws.cell(1, c).value and str(ws.cell(1, c).value).strip().lower() != "total"]
        fila = {}
        for r in range(2, ws.max_row + 1):
            t = str(ws.cell(r, 1).value or "").strip().lower()
            if t.startswith("ventas"):
                fila["ventas"] = r
            elif t.startswith("costo"):
                fila["costo"] = r
        if not cols or len(fila) < 2:
            continue
        def num(r, c):
            v = ws.cell(r, c).value
            return rnd(v) if isinstance(v, (int, float)) else 0
        out[ws.title.strip().upper()] = LineasEmpresa(
            ws.title.strip().upper(), [str(ws.cell(1, c).value).strip() for c in cols],
            [num(fila["ventas"], c) for c in cols], [num(fila["costo"], c) for c in cols])
    return out


CONCEPTOS = ["Ventas Netas", "Costo de Ventas", "UTILIDAD BRUTA", "Gastos de Administración", "Gastos de Ventas", "Otros Ingresos",
             "UTILIDAD OPERATIVA", "Ingresos Financieros", "Gastos Financieros", "Diferencia de Cambio Neto",
             "UTILIDAD ANTES DE IMPUESTO A LA RENTA", "Impuesto a la Renta", "UTILIDAD NETA"]


def distribuir(le, gp):
    """gp: dict con enteros del G.P. acumulado: ventas, costo, adm, vta, otros, ifin, gfin, dc, ir (ir negativo).
    Devuelve (matriz {concepto: [valor por linea]}, validaciones)."""
    n = len(le.nombres)
    pesos_v = [max(v, 0) for v in le.ventas]
    mat = {"Ventas Netas": list(le.ventas), "Costo de Ventas": list(le.costo)}
    mat["UTILIDAD BRUTA"] = [a + b for a, b in zip(mat["Ventas Netas"], mat["Costo de Ventas"])]
    for nombre, clave in (("Gastos de Administración", "adm"), ("Gastos de Ventas", "vta"), ("Otros Ingresos", "otros"),
                          ("Ingresos Financieros", "ifin"), ("Gastos Financieros", "gfin"), ("Diferencia de Cambio Neto", "dc")):
        mat[nombre] = repartir(gp[clave], pesos_v)
    mat["UTILIDAD OPERATIVA"] = [mat["UTILIDAD BRUTA"][i] + mat["Gastos de Administración"][i] + mat["Gastos de Ventas"][i] + mat["Otros Ingresos"][i] for i in range(n)]
    mat["UTILIDAD ANTES DE IMPUESTO A LA RENTA"] = [mat["UTILIDAD OPERATIVA"][i] + mat["Ingresos Financieros"][i] + mat["Gastos Financieros"][i] + mat["Diferencia de Cambio Neto"][i] for i in range(n)]
    uai = mat["UTILIDAD ANTES DE IMPUESTO A LA RENTA"]
    mat["Impuesto a la Renta"] = repartir(gp["ir"], [max(u, 0) for u in uai] if sum(max(u, 0) for u in uai) > 0 else pesos_v)
    mat["UTILIDAD NETA"] = [uai[i] + mat["Impuesto a la Renta"][i] for i in range(n)]
    val = []
    dv, dc = sum(le.ventas) - gp["ventas"], sum(le.costo) - gp["costo"]
    val.append(dict(grupo="Líneas de negocio", check=f"{le.emp}: ventas por línea = ventas del G.P.", detalle=f"líneas {sum(le.ventas):,} | G.P. {gp['ventas']:,}",
                    valor=dv, estado="OK" if abs(dv) <= 2 else "ERROR"))
    val.append(dict(grupo="Líneas de negocio", check=f"{le.emp}: costo por línea = costo de ventas del G.P.", detalle=f"líneas {sum(le.costo):,} | G.P. {gp['costo']:,}",
                    valor=dc, estado="OK" if abs(dc) <= 2 else "ERROR"))
    if abs(dv) > 2 or abs(dc) > 2:
        val.append(dict(grupo="Líneas de negocio", check=f"{le.emp}: ¿el archivo de líneas es del periodo seleccionado?",
                        detalle="El archivo no trae periodo: debe ser el acumulado al mes elegido.", valor=None, estado="ALERTA"))
    return mat, val
