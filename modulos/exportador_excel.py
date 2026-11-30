"""Exportador gerencial de tablas a Excel, independiente de las vistas en pantalla."""
from pathlib import Path
import io
import numpy as np
import pandas as pd
import streamlit as st
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill, Border, Side, Alignment
from openpyxl.utils import get_column_letter

from .ventas_categorias import obtener_ventas_periodo
from .kardex import ejecutar_cruce_ventas_kardex, clasificar_movimiento
from .produccion_rentabilidad import cruzar_produccion_costo_venta
from .resumen_anual import MESES_NOMBRES


TABLAS = {
    "Ventas por categoría": ("1_Ventas_Categorias", "Ventas agrupadas por categoría"),
    "Ventas por marca": ("1_Ventas_Categorias", "Ventas agrupadas por categoría y marca"),
    "Ventas por ítem": ("1_Ventas_Categorias", "Ventas agrupadas por ítem"),
    "Comparativo interanual ventas por categoría": ("1_Ventas_Categorias", "Comparativo de ventas y unidades por categoría"),
    "Comparativo interanual ventas por marca": ("1_Ventas_Categorias", "Comparativo de ventas y unidades por categoría y marca"),
    "Comparativo interanual ventas por ítem": ("1_Ventas_Categorias", "Comparativo de ventas y unidades por artículo"),
    "Top productos por monto": ("2_Rankings_Top", "Productos ordenados por venta"),
    "Top productos por unidades": ("2_Rankings_Top", "Productos ordenados por unidades"),
    "Top clientes por monto": ("2_Rankings_Top", "Clientes ordenados por venta"),
    "Top clientes por unidades": ("2_Rankings_Top", "Clientes ordenados por unidades"),
    "Rentabilidad actual": ("3_Kardex_Rentabilidad", "Ventas cruzadas, costo, utilidad y margen"),
    "Rentabilidad comparativa": ("3_Kardex_Rentabilidad", "Comparativo interanual por categoría"),
    "Rentabilidad comparativa por marca": ("3_Kardex_Rentabilidad", "Comparativo interanual por categoría y marca"),
    "Detalle por documento Kardex": ("3_Kardex_Rentabilidad", "Detalle completo del cruce por documento e ítem"),
    "Auditoría de diferencias Kardex": ("3_Kardex_Rentabilidad", "Documentos con diferencia entre cantidad facturada y despachada"),
    "Compras e importaciones": ("4_Kardex_Operativo", "Movimientos clasificados como compra e importación"),
    "Consumos operativos": ("4_Kardex_Operativo", "Movimientos clasificados como consumo"),
    "Producción valorizada": ("4_Kardex_Operativo", "Movimientos de producción"),
    "Matriz mensual de ventas": ("5_Resumen_Mensual", "Ventas mensuales en moneda seleccionada"),
    "Matriz mensual de unidades vendidas": ("5_Resumen_Mensual", "Unidades vendidas por mes"),
    "Matriz mensual de ventas cruzadas": ("5_Resumen_Mensual", "Ventas reconocidas por despacho y mes"),
    "Matriz mensual de costo": ("5_Resumen_Mensual", "Costo Kardex por mes"),
    "Matriz mensual de utilidad": ("5_Resumen_Mensual", "Utilidad bruta por mes"),
    "Matriz mensual de unidades despachadas": ("5_Resumen_Mensual", "Unidades despachadas por mes"),
    "Matriz mensual de producción": ("5_Resumen_Mensual", "Valorización de producción por mes"),
    "Matriz mensual de unidades producidas": ("5_Resumen_Mensual", "Unidades producidas por mes"),
    "Producción vs. costo vs. venta": ("6_Prod_vs_Costo_Venta", "Consolidado de ítems fabricados"),
    "Comparativo interanual producción": ("6_Prod_vs_Costo_Venta", "Comparación interanual de producción, costo y venta"),
}


def _num(s):
    return pd.to_numeric(s, errors="coerce").fillna(0)


def _con_tipo_venta(df, maestro):
    if df.empty:
        return df.copy()
    out = df.copy()
    if "TipoVenta" not in maestro.columns:
        out["TipoVenta"] = "SIN CLASIFICAR"
        return out
    key = "ItemCodigo" if "ItemCodigo" in out.columns else "Item"
    mapa = maestro[["Item", "TipoVenta"]].copy()
    mapa["Item"] = mapa["Item"].astype(str).str.strip()
    mapa["TipoVenta"] = mapa["TipoVenta"].fillna("SIN CLASIFICAR").astype(str).str.strip().str.upper()
    mapa = mapa.drop_duplicates("Item", keep="last").set_index("Item")["TipoVenta"]
    out[key] = out[key].astype(str).str.strip()
    out["TipoVenta"] = out[key].map(mapa).fillna("SIN CLASIFICAR")
    if "Item" not in out.columns:
        out["Item"] = out[key]
    return out


def _filtrar_tv(df, seleccion):
    if df.empty or "TipoVenta" not in df.columns:
        return df.copy()
    return df[df["TipoVenta"].fillna("SIN CLASIFICAR").astype(str).str.upper().isin(seleccion)].copy()


def _con_total(df, columnas_grupo, columnas_suma):
    if df.empty:
        return df.copy()
    out = df.copy()
    fila = {c: "" for c in out.columns}
    if columnas_grupo:
        fila[columnas_grupo[0]] = "TOTAL GENERAL"
    for c in columnas_suma:
        fila[c] = pd.to_numeric(out[c], errors="coerce").fillna(0).sum()
    return pd.concat([out, pd.DataFrame([fila])], ignore_index=True)


def _matriz_mensual(df, columnas_grupo, columna_valor, periodo_col="Periodo_Mes"):
    if df.empty:
        return pd.DataFrame()
    tmp = df.copy()
    tmp[periodo_col] = tmp[periodo_col].astype(str)
    tmp["Mes"] = tmp[periodo_col].str.slice(4, 6).map(MESES_NOMBRES)
    piv = tmp.pivot_table(index=columnas_grupo, columns="Mes", values=columna_valor, aggfunc="sum", fill_value=0).reset_index()
    meses = [m for m in MESES_NOMBRES.values() if m in piv.columns]
    piv = piv[columnas_grupo + meses].copy()
    piv["Total Periodo"] = piv[meses].sum(axis=1)
    piv = piv.sort_values("Total Periodo", ascending=False).reset_index(drop=True)
    return _con_total(piv, columnas_grupo, meses + ["Total Periodo"])


def _agregar_seccion(ws, titulo, df, fila_inicio):
    if df is None or df.empty:
        return fila_inicio
    ncols = max(1, len(df.columns))
    ws.merge_cells(start_row=fila_inicio, start_column=1, end_row=fila_inicio, end_column=ncols)
    celda = ws.cell(fila_inicio, 1, titulo.upper())
    celda.font = Font(name="Calibri", size=11, bold=True, color="1B4F72")
    celda.alignment = Alignment(vertical="center")
    ws.row_dimensions[fila_inicio].height = 22
    header_row = fila_inicio + 1
    for j, col in enumerate(df.columns, 1):
        c = ws.cell(header_row, j, str(col))
        c.font = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1F618D")
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        c.border = Border(left=Side(style="thin", color="1F618D"), right=Side(style="thin", color="1F618D"), top=Side(style="thin", color="1F618D"), bottom=Side(style="thin", color="1F618D"))
    for i, row in enumerate(df.itertuples(index=False, name=None), header_row + 1):
        for j, value in enumerate(row, 1):
            if pd.isna(value):
                value = None
            c = ws.cell(i, j, value)
            c.alignment = Alignment(vertical="center")
            c.font = Font(name="Calibri", size=11)
            c.border = Border(left=Side(style="thin", color="BFBFBF"), right=Side(style="thin", color="BFBFBF"), top=Side(style="thin", color="BFBFBF"), bottom=Side(style="thin", color="BFBFBF"))
            nombre = str(df.columns[j - 1]).lower()
            if isinstance(value, (int, float, np.integer, np.floating)):
                if "%" in nombre or "margen" in nombre or "participacion" in nombre:
                    c.number_format = '0.00"%"'
                elif any(x in nombre for x in ["venta", "costo", "utilidad", "monto", "precio", "valor"]):
                    c.number_format = '#,##0.00;[Red](#,##0.00)'
                else:
                    c.number_format = '#,##0.00;[Red](#,##0.00)'
        if any(str(v).strip().upper() == "TOTAL GENERAL" for v in row if isinstance(v, str)):
            for j in range(1, ncols + 1):
                ws.cell(i, j).font = Font(bold=True, color="1F1F1F")
                ws.cell(i, j).fill = PatternFill("solid", fgColor="D9EAF7")
    return header_row + len(df) + 2


def _construir_libro(tablas_seleccionadas, metadatos, plantilla_path):
    # Se reutilizan los nombres y el orden de pestañas del modelo proporcionado.
    if Path(plantilla_path).exists():
        plantilla = load_workbook(plantilla_path, read_only=True)
        nombres = plantilla.sheetnames
        plantilla.close()
    else:
        nombres = ["0_Indice_Modelos"] + list(dict.fromkeys(v[0] for v in TABLAS.values()))
    wb = Workbook()
    ws0 = wb.active
    ws0.title = nombres[0]
    for nombre in nombres[1:]:
        wb.create_sheet(nombre)
    indice = ws0
    indice.append(["REPORTE", "PESTAÑA", "DESCRIPCIÓN"])
    indice.append(["Empresa", metadatos["empresa"], ""])
    indice.append(["Periodo", f"{metadatos['p_inicio']} - {metadatos['p_fin']}", ""])
    indice.append(["Moneda", metadatos["moneda"], ""])
    indice.append(["Tipos de venta", ", ".join(metadatos["tipos_venta"]), "Filtro aplicado solo a este Excel"])
    indice.append(["", "", ""])
    for etiqueta, df in tablas_seleccionadas.items():
        nombre_hoja, descripcion = TABLAS[etiqueta]
        indice.append([etiqueta, nombre_hoja, descripcion])
    for etiqueta, df in tablas_seleccionadas.items():
        nombre_hoja, _ = TABLAS[etiqueta]
        ws = wb[nombre_hoja]
        inicio = 1 if ws.max_row == 1 and ws["A1"].value is None else ws.max_row + 1
        _agregar_seccion(ws, etiqueta, df, inicio)
    # Estilo uniforme, tamaños, congelación y filtros visuales.
    for ws in wb.worksheets:
        ws.sheet_view.showGridLines = False
        ws.freeze_panes = "A2"
        ws.sheet_properties.pageSetUpPr.fitToPage = True
        ws.page_setup.fitToWidth = 1
        ws.page_setup.fitToHeight = 0
        ws.page_setup.orientation = "landscape"
        for col in range(1, ws.max_column + 1):
            letra = get_column_letter(col)
            max_len = 10
            for cell in ws[letra]:
                if cell.value is not None:
                    max_len = max(max_len, min(len(str(cell.value)) + 2, 42))
            ws.column_dimensions[letra].width = min(max_len, 42)
        if ws.max_row >= 1:
            for c in ws[1]:
                c.font = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
                c.fill = PatternFill("solid", fgColor="1F618D")
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def preparar_tablas(ctx, seleccion_tv, seleccion_tablas, top_n=10):
    df_ventas = ctx["df_ventas"]
    df_tc = ctx["df_tc"]
    df_maestro = ctx["df_maestro"].copy()
    if "Descripcion" not in df_maestro.columns and "ItemTipo" in df_maestro.columns:
        df_maestro["Descripcion"] = df_maestro["ItemTipo"].fillna("").astype(str).str.strip()
    df_k = ctx.get("df_kardex")
    empresa, moneda = ctx["empresa"], ctx["moneda"]
    p_ini, p_fin = str(ctx["p_inicio"]), str(ctx["p_fin"])
    p_ini_ant, p_fin_ant = str(int(p_ini) - 100), str(int(p_fin) - 100)
    simb = "S/" if moneda == "SOLES" else "$"
    if "TipoVenta" in df_maestro.columns:
        df_maestro["TipoVenta"] = df_maestro["TipoVenta"].fillna("SIN CLASIFICAR").astype(str).str.strip().str.upper()
    cols_m = [c for c in ["Item", "Tipo_Categoria", "Marca_Descripcion", "Descripcion", "TipoVenta"] if c in df_maestro.columns]

    ventas_act = obtener_ventas_periodo(df_ventas, df_tc, df_maestro, empresa, moneda, p_ini, p_fin)
    ventas_ant = obtener_ventas_periodo(df_ventas, df_tc, df_maestro, empresa, moneda, p_ini_ant, p_fin_ant)
    ventas_act = _con_tipo_venta(ventas_act, df_maestro)
    ventas_ant = _con_tipo_venta(ventas_ant, df_maestro)
    ventas_act = _filtrar_tv(ventas_act, seleccion_tv)
    ventas_ant = _filtrar_tv(ventas_ant, seleccion_tv)
    tablas = {}

    # 1. Ventas por niveles de detalle.
    for etiqueta, grupos in [
        ("Ventas por categoría", ["Tipo_Categoria"]),
        ("Ventas por marca", ["Tipo_Categoria", "Marca_Descripcion"]),
        ("Ventas por ítem", ["Tipo_Categoria", "Marca_Descripcion", "ItemCodigo", "Descripcion"]),
    ]:
        if etiqueta in seleccion_tablas and not ventas_act.empty:
            grupos = [c for c in grupos if c in ventas_act.columns]
            d = ventas_act.groupby(grupos, as_index=False, dropna=False).agg(
                CantidadPedida=("CantidadPedida", "sum"), Monto_Convertido=("Monto_Convertido", "sum")
            ).sort_values("Monto_Convertido", ascending=False)
            tablas[etiqueta] = _con_total(d, grupos, ["CantidadPedida", "Monto_Convertido"])

    # Comparativos interanuales comerciales por los mismos niveles de detalle.
    for etiqueta, grupos in [
        ("Comparativo interanual ventas por categoría", ["Tipo_Categoria"]),
        ("Comparativo interanual ventas por marca", ["Tipo_Categoria", "Marca_Descripcion"]),
        ("Comparativo interanual ventas por ítem", ["Tipo_Categoria", "Marca_Descripcion", "ItemCodigo", "Descripcion"]),
    ]:
        if etiqueta in seleccion_tablas and (not ventas_ant.empty or not ventas_act.empty):
            grupos = [c for c in grupos if c in ventas_act.columns or c in ventas_ant.columns]
            def agrupar_periodo(d, sufijo):
                if d.empty:
                    return pd.DataFrame(columns=grupos + [f"Unidades_{sufijo}", f"Ventas_{sufijo}"])
                return d.groupby(grupos, as_index=False, dropna=False).agg(
                    **{f"Unidades_{sufijo}": ("CantidadPedida", "sum"), f"Ventas_{sufijo}": ("Monto_Convertido", "sum")}
                )
            anterior = agrupar_periodo(ventas_ant, "Anterior")
            actual = agrupar_periodo(ventas_act, "Actual")
            comp = anterior.merge(actual, on=grupos, how="outer").fillna(0)
            comp["Var_Ventas_%"] = np.where(comp["Ventas_Anterior"] != 0, (comp["Ventas_Actual"] - comp["Ventas_Anterior"]) / comp["Ventas_Anterior"].abs() * 100, 0)
            comp["Var_Unidades_%"] = np.where(comp["Unidades_Anterior"] != 0, (comp["Unidades_Actual"] - comp["Unidades_Anterior"]) / comp["Unidades_Anterior"].abs() * 100, 0)
            tablas[etiqueta] = comp.sort_values("Ventas_Actual", ascending=False)

    # 2. Rankings: monto y cantidad, manteniendo las dimensiones del módulo original.
    if not ventas_act.empty:
        if "Descripcion" not in ventas_act.columns:
            ventas_act["Descripcion"] = "SIN DESCRIPCIÓN"
        if "ClienteRUC" not in ventas_act.columns:
            ventas_act["ClienteRUC"] = "SIN RUC"
        if "ClienteNombre" not in ventas_act.columns:
            ventas_act["ClienteNombre"] = "SIN NOMBRE"
        p = ventas_act.groupby(["ItemCodigo", "Descripcion"], as_index=False).agg(
            CantidadPedida=("CantidadPedida", "sum"), Monto_Convertido=("Monto_Convertido", "sum")
        )
        c = ventas_act.groupby(["ClienteRUC", "ClienteNombre"], as_index=False).agg(
            CantidadPedida=("CantidadPedida", "sum"), Monto_Convertido=("Monto_Convertido", "sum")
        )
        for etiqueta, d, campo in [
            ("Top productos por monto", p, "Monto_Convertido"),
            ("Top productos por unidades", p, "CantidadPedida"),
            ("Top clientes por monto", c, "Monto_Convertido"),
            ("Top clientes por unidades", c, "CantidadPedida"),
        ]:
            if etiqueta in seleccion_tablas:
                tablas[etiqueta] = d.sort_values(campo, ascending=False).head(top_n).reset_index(drop=True)

    # 3. Rentabilidad Kardex; se reutiliza la función de cruce del módulo original.
    cruce_act = cruce_ant = pd.DataFrame()
    if df_k is not None and any(x in seleccion_tablas for x in ["Rentabilidad actual", "Rentabilidad comparativa", "Rentabilidad comparativa por marca", "Detalle por documento Kardex", "Auditoría de diferencias Kardex"]):
        maestro_k = df_maestro.copy()
        if "TipoVenta" in maestro_k.columns:
            maestro_k = maestro_k[maestro_k["TipoVenta"].isin(seleccion_tv)].copy()
        cruce_act = ejecutar_cruce_ventas_kardex(df_k, df_ventas, df_tc, maestro_k, cols_m, empresa, moneda, p_ini, p_fin)
        cruce_ant = ejecutar_cruce_ventas_kardex(df_k, df_ventas, df_tc, maestro_k, cols_m, empresa, moneda, p_ini_ant, p_fin_ant)
        if not cruce_act.empty:
            grupos = [c for c in ["Tipo_Categoria", "Marca_Descripcion"] if c in cruce_act.columns]
            resumen = cruce_act.groupby(grupos, as_index=False, dropna=False).agg(
                Ventas=("Ventas", "sum"), Costo=("Costo", "sum"), Utilidad=("Utilidad", "sum")
            )
            resumen["Margen_%"] = np.where(resumen["Ventas"] != 0, resumen["Utilidad"] / resumen["Ventas"] * 100, 0)
            if "Rentabilidad actual" in seleccion_tablas:
                tablas["Rentabilidad actual"] = _con_total(resumen.sort_values("Ventas", ascending=False), grupos, ["Ventas", "Costo", "Utilidad"])
                if not tablas["Rentabilidad actual"].empty:
                    ix = tablas["Rentabilidad actual"].index[-1]
                    tablas["Rentabilidad actual"].loc[ix, "Margen_%"] = (resumen["Utilidad"].sum() / resumen["Ventas"].sum() * 100) if resumen["Ventas"].sum() else 0
            if "Detalle por documento Kardex" in seleccion_tablas:
                tablas["Detalle por documento Kardex"] = cruce_act.copy()
            if "Auditoría de diferencias Kardex" in seleccion_tablas:
                dif = cruce_act[cruce_act["Dif_Cant"].round(6) != 0].copy()
                if not dif.empty:
                    tablas["Auditoría de diferencias Kardex"] = dif
        if "Rentabilidad comparativa" in seleccion_tablas:
            if not cruce_act.empty or not cruce_ant.empty:
                a = cruce_ant.groupby("Tipo_Categoria", as_index=False).agg(Ventas_Anterior=("Ventas", "sum"), Costo_Anterior=("Costo", "sum"), Utilidad_Anterior=("Utilidad", "sum")) if not cruce_ant.empty else pd.DataFrame(columns=["Tipo_Categoria", "Ventas_Anterior", "Costo_Anterior", "Utilidad_Anterior"])
                b = cruce_act.groupby("Tipo_Categoria", as_index=False).agg(Ventas_Actual=("Ventas", "sum"), Costo_Actual=("Costo", "sum"), Utilidad_Actual=("Utilidad", "sum")) if not cruce_act.empty else pd.DataFrame(columns=["Tipo_Categoria", "Ventas_Actual", "Costo_Actual", "Utilidad_Actual"])
                comp = a.merge(b, on="Tipo_Categoria", how="outer").fillna(0)
                comp["Var_Ventas_%"] = np.where(comp["Ventas_Anterior"] != 0, (comp["Ventas_Actual"] - comp["Ventas_Anterior"]) / comp["Ventas_Anterior"].abs() * 100, 0)
                tablas["Rentabilidad comparativa"] = comp.sort_values("Ventas_Actual", ascending=False)
        if "Rentabilidad comparativa por marca" in seleccion_tablas and (not cruce_act.empty or not cruce_ant.empty):
            dims = ["Tipo_Categoria", "Marca_Descripcion"]
            a = cruce_ant.groupby(dims, as_index=False).agg(Ventas_Anterior=("Ventas", "sum"), Costo_Anterior=("Costo", "sum"), Utilidad_Anterior=("Utilidad", "sum")) if not cruce_ant.empty else pd.DataFrame(columns=dims + ["Ventas_Anterior", "Costo_Anterior", "Utilidad_Anterior"])
            b = cruce_act.groupby(dims, as_index=False).agg(Ventas_Actual=("Ventas", "sum"), Costo_Actual=("Costo", "sum"), Utilidad_Actual=("Utilidad", "sum")) if not cruce_act.empty else pd.DataFrame(columns=dims + ["Ventas_Actual", "Costo_Actual", "Utilidad_Actual"])
            comp_m = a.merge(b, on=dims, how="outer").fillna(0)
            comp_m["Var_Ventas_%"] = np.where(comp_m["Ventas_Anterior"] != 0, (comp_m["Ventas_Actual"] - comp_m["Ventas_Anterior"]) / comp_m["Ventas_Anterior"].abs() * 100, 0)
            comp_m["Var_Costo_%"] = np.where(comp_m["Costo_Anterior"] != 0, (comp_m["Costo_Actual"] - comp_m["Costo_Anterior"]) / comp_m["Costo_Anterior"].abs() * 100, 0)
            tablas["Rentabilidad comparativa por marca"] = comp_m.sort_values("Ventas_Actual", ascending=False)

    # 4. Kardex operativo: conserva los signos y reglas de cada pestaña original.
    if df_k is not None and any(x in seleccion_tablas for x in ["Compras e importaciones", "Consumos operativos", "Producción valorizada"]):
        k = df_k.copy()
        k["CompaniaSocio"] = k["CompaniaSocio"].astype(str).str.strip()
        k["Periodo"] = k["Periodo"].astype(str).str.strip()
        k["Item"] = k["Item"].astype(str).str.strip()
        k = k[(k["CompaniaSocio"] == empresa) & (k["Periodo"] >= p_ini) & (k["Periodo"] <= p_fin)].copy()
        items_tv = set(df_maestro[df_maestro["TipoVenta"].isin(seleccion_tv)]["Item"]) if "TipoVenta" in df_maestro.columns else set(df_maestro["Item"])
        k = k[k["Item"].isin(items_tv)].copy()
        if not k.empty:
            k["Tipo_Movimiento"] = clasificar_movimiento(k)
            k["Cantidad"] = _num(k["Cantidad"])
            monto_col = "MontoTotal" if moneda == "SOLES" else "MontoTotalDolares"
            k["Monto_Kardex"] = _num(k[monto_col])
            maestro_cols = [c for c in ["Item", "Tipo_Categoria", "Marca_Descripcion"] if c in df_maestro.columns]
            if "DescripcionLocal" not in k.columns and "Descripcion" not in k.columns and "Descripcion" in df_maestro.columns:
                maestro_cols.append("Descripcion")
            k = k.merge(df_maestro[maestro_cols].drop_duplicates("Item", keep="last"), on="Item", how="left")
            k["Tipo_Categoria"] = k.get("Tipo_Categoria", pd.Series(index=k.index, dtype=object)).fillna("SIN CATEGORÍA")
            col_desc = "DescripcionLocal" if "DescripcionLocal" in k.columns else ("Descripcion" if "Descripcion" in k.columns else None)
            if col_desc:
                k[col_desc] = k[col_desc].fillna("SIN DESCRIPCIÓN").astype(str).str.strip()

            if "Compras e importaciones" in seleccion_tablas:
                d = k[k["Tipo_Movimiento"].isin(["COMPRA", "IMPORTACION"])].copy()
                grupos = [c for c in ["Tipo_Movimiento", "Tipo_Categoria", "Item", col_desc] if c and c in d.columns]
                if not d.empty:
                    tablas["Compras e importaciones"] = d.groupby(grupos, as_index=False, dropna=False).agg(Cantidad=("Cantidad", "sum"), Monto_Total=("Monto_Kardex", "sum"))
            if "Consumos operativos" in seleccion_tablas:
                d = k[k["Tipo_Movimiento"] == "CONSUMO"].copy()
                d["Costo_Consumo"] = d["Monto_Kardex"] * -1
                grupos = [c for c in ["Tipo_Categoria", "Item", col_desc] if c and c in d.columns]
                if not d.empty:
                    tablas["Consumos operativos"] = d.groupby(grupos, as_index=False, dropna=False).agg(Cantidad=("Cantidad", "sum"), Monto_Total=("Costo_Consumo", "sum"))
            if "Producción valorizada" in seleccion_tablas:
                d = k[k["Tipo_Movimiento"] == "PRODUCCION"].copy()
                grupos = [c for c in ["Tipo_Categoria", "Marca_Descripcion", "Item", col_desc] if c and c in d.columns]
                if not d.empty:
                    tablas["Producción valorizada"] = d.groupby(grupos, as_index=False, dropna=False).agg(Cantidad=("Cantidad", "sum"), Monto_Total=("Monto_Kardex", "sum"))

    # 5. Resumen mensual. La facturación reconocida se prorratea por documento/ítem.
    cols_agrup = [c for c in ["Tipo_Categoria", "Item", "Descripcion"] if c in df_maestro.columns]
    if not cols_agrup:
        cols_agrup = ["ItemCodigo"]
    ventas_mes = ventas_act.copy()
    if not ventas_mes.empty:
        ventas_mes["Periodo_Mes"] = ventas_mes["VoucherPeriodo"].astype(str).str.strip()
        if "Item" not in ventas_mes.columns:
            ventas_mes["Item"] = ventas_mes["ItemCodigo"].astype(str).str.strip()
        for etiqueta, campo in [("Matriz mensual de ventas", "Monto_Convertido"), ("Matriz mensual de unidades vendidas", "CantidadPedida")]:
            if etiqueta in seleccion_tablas:
                grupos = [c for c in cols_agrup if c in ventas_mes.columns]
                tablas[etiqueta] = _matriz_mensual(ventas_mes, grupos, campo)
    if df_k is not None and any(x in seleccion_tablas for x in ["Matriz mensual de ventas cruzadas", "Matriz mensual de costo", "Matriz mensual de utilidad", "Matriz mensual de unidades despachadas", "Matriz mensual de producción", "Matriz mensual de unidades producidas"]):
        k = df_k.copy()
        k["CompaniaSocio"] = k["CompaniaSocio"].astype(str).str.strip()
        k["Periodo"] = k["Periodo"].astype(str).str.strip()
        k = k[(k["CompaniaSocio"] == empresa) & (k["Periodo"] >= p_ini) & (k["Periodo"] <= p_fin)].copy()
        k["Item"] = k["Item"].astype(str).str.strip()
        items_tv = set(df_maestro[df_maestro["TipoVenta"].isin(seleccion_tv)]["Item"]) if "TipoVenta" in df_maestro.columns else set(df_maestro["Item"])
        k = k[k["Item"].isin(items_tv)].copy()
        k["Cantidad"] = _num(k["Cantidad"])
        monto_col = "MontoTotal" if moneda == "SOLES" else "MontoTotalDolares"
        k["Monto_Kardex"] = _num(k[monto_col])
        k["Periodo_Mes"] = k["Periodo"].astype(str)
        k = k.merge(df_maestro[[c for c in ["Item", "Tipo_Categoria", "Descripcion"] if c in df_maestro.columns]], on="Item", how="left")
        k["Tipo_Categoria"] = k.get("Tipo_Categoria", pd.Series(index=k.index, dtype=object)).fillna("SIN CATEGORÍA")
        grupos = [c for c in cols_agrup if c in k.columns]
        kv = k[k["TransaccionCodigo"].isin(["AVT", "VTA", "VTI"])].copy()
        if not kv.empty and any(x in seleccion_tablas for x in ["Matriz mensual de ventas cruzadas", "Matriz mensual de costo", "Matriz mensual de utilidad", "Matriz mensual de unidades despachadas"]):
            kv["Doc_Cruce"] = kv["ReferenciaNumeroDocumento.1"].fillna("").astype(str).str.strip()
            kv["Costo"] = kv["Monto_Kardex"] * -1
            ka = kv.groupby(["Periodo_Mes", "Doc_Cruce", "Item"], as_index=False).agg(Cant_Kardex=("Cantidad", "sum"), Costo=("Costo", "sum"))
            vv = df_ventas[df_ventas["CompaniaSocio"].astype(str).str.strip() == empresa].copy()
            vv["Doc_Cruce"] = vv["NumeroDocumento"].fillna("").astype(str).str.strip()
            vv["Item"] = vv["ItemCodigo"].astype(str).str.strip()
            keys = set(zip(ka["Doc_Cruce"], ka["Item"]))
            vv = vv[vv.set_index(["Doc_Cruce", "Item"]).index.isin(keys)].copy()
            vv["Fecha_Clave"] = vv["FechaDocumento"].astype(str).str.slice(0, 10).str.strip()
            vv = vv.merge(df_tc[["Fecha_Clave_Busqueda", "Oficial Venta"]], left_on="Fecha_Clave", right_on="Fecha_Clave_Busqueda", how="left")
            vv["Oficial Venta"] = vv["Oficial Venta"].ffill()
            vv["Monto"] = _num(vv["Monto"])
            vv["CantidadPedida"] = _num(vv["CantidadPedida"])
            ex = (moneda == "SOLES") & (vv["MonedaDocumento"] == "EX")
            lo = (moneda == "DÓLARES") & (vv["MonedaDocumento"] == "LO")
            vv["Ventas_Facturadas"] = np.where(ex, vv["Monto"] * vv["Oficial Venta"], np.where(lo, vv["Monto"] / vv["Oficial Venta"], vv["Monto"]))
            va = vv.groupby(["Doc_Cruce", "Item"], as_index=False).agg(Cant_Ventas=("CantidadPedida", "sum"), Ventas_Facturadas=("Ventas_Facturadas", "sum"))
            from .prorrateo import prorratear_ventas_mensuales
            cru = prorratear_ventas_mensuales(ka, va)
            cru["Periodo_Mes"] = cru["Periodo_Mes"].astype(str)
            cru = cru.merge(df_maestro[[c for c in ["Item", "Tipo_Categoria", "Descripcion"] if c in df_maestro.columns]], on="Item", how="left")
            cru["Tipo_Categoria"] = cru.get("Tipo_Categoria", pd.Series(index=cru.index, dtype=object)).fillna("SIN CATEGORÍA")
            gr = [c for c in grupos if c in cru.columns]
            for etiqueta, campo in [("Matriz mensual de ventas cruzadas", "Ventas"), ("Matriz mensual de costo", "Costo"), ("Matriz mensual de utilidad", "Utilidad"), ("Matriz mensual de unidades despachadas", "Unidades_Despachadas")]:
                if etiqueta in seleccion_tablas:
                    tablas[etiqueta] = _matriz_mensual(cru, gr, campo)
        prod = k[k["TransaccionCodigo"].isin(["API", "PRI"])].copy()
        if not prod.empty:
            prod["Monto_Produccion"] = prod["Monto_Kardex"]
            for etiqueta, campo in [("Matriz mensual de producción", "Monto_Produccion"), ("Matriz mensual de unidades producidas", "Cantidad")]:
                if etiqueta in seleccion_tablas:
                    gr = [c for c in grupos if c in prod.columns]
                    tablas[etiqueta] = _matriz_mensual(prod, gr, campo)

    # 6. Consolidado de producción vs costo vs venta.
    if "Producción vs. costo vs. venta" in seleccion_tablas and df_k is not None:
        maestro_prod = df_maestro.copy()
        if "TipoVenta" in maestro_prod.columns:
            maestro_prod = maestro_prod[maestro_prod["TipoVenta"].isin(seleccion_tv)].copy()
        df_prod = cruzar_produccion_costo_venta(df_k, df_ventas, df_tc, maestro_prod, cols_m, empresa, moneda, p_ini, p_fin)
        if not df_prod.empty:
            df_prod["Margen_%"] = np.where(df_prod["Monto_Venta"] != 0, df_prod["Utilidad"] / df_prod["Monto_Venta"] * 100, 0)
            tablas["Producción vs. costo vs. venta"] = df_prod.sort_values("Monto_Prod", ascending=False)

    if "Comparativo interanual producción" in seleccion_tablas and df_k is not None:
        maestro_prod = df_maestro.copy()
        if "TipoVenta" in maestro_prod.columns:
            maestro_prod = maestro_prod[maestro_prod["TipoVenta"].isin(seleccion_tv)].copy()
        prod_ant = cruzar_produccion_costo_venta(df_k, df_ventas, df_tc, maestro_prod, cols_m, empresa, moneda, p_ini_ant, p_fin_ant)
        prod_act = cruzar_produccion_costo_venta(df_k, df_ventas, df_tc, maestro_prod, cols_m, empresa, moneda, p_ini, p_fin)
        dims = [c for c in ["Tipo_Categoria", "Marca_Descripcion"] if c in maestro_prod.columns]
        if not prod_ant.empty or not prod_act.empty:
            medidas = {"Cant_Prod": "Cant_Prod", "Monto_Prod": "Produccion", "Costo_Venta": "Costo", "Monto_Venta": "Venta"}
            def resumen_prod(d, suf):
                if d.empty:
                    return pd.DataFrame(columns=dims + [f"{v}_{suf}" for v in medidas.values()])
                return d.groupby(dims, as_index=False).agg(**{f"{v}_{suf}": (c, "sum") for c, v in medidas.items()})
            pa, pc = resumen_prod(prod_ant, "Anterior"), resumen_prod(prod_act, "Actual")
            comp_prod = pa.merge(pc, on=dims, how="outer").fillna(0)
            comp_prod["Var_Produccion_%"] = np.where(comp_prod["Produccion_Anterior"] != 0, (comp_prod["Produccion_Actual"] - comp_prod["Produccion_Anterior"]) / comp_prod["Produccion_Anterior"].abs() * 100, 0)
            comp_prod["Var_Venta_%"] = np.where(comp_prod["Venta_Anterior"] != 0, (comp_prod["Venta_Actual"] - comp_prod["Venta_Anterior"]) / comp_prod["Venta_Anterior"].abs() * 100, 0)
            tablas["Comparativo interanual producción"] = comp_prod.sort_values("Produccion_Actual", ascending=False)

    return {k: v for k, v in tablas.items() if k in seleccion_tablas and v is not None and not v.empty}


def render(ctx):
    st.subheader("📤 Exportación de tablas a Excel")
    st.caption("Este filtro se aplica únicamente al archivo Excel generado. No modifica los datos ni los filtros de los demás módulos.")
    df_m = ctx["df_maestro"].copy()
    if "Descripcion" not in df_m.columns and "ItemTipo" in df_m.columns:
        df_m["Descripcion"] = df_m["ItemTipo"].fillna("").astype(str).str.strip()
    if "TipoVenta" in df_m.columns:
        df_v = ctx["df_ventas"]
        empresa = ctx["empresa"]
        p_ini, p_fin = str(ctx["p_inicio"]), str(ctx["p_fin"])
        p_ini_ant, p_fin_ant = str(int(p_ini) - 100), str(int(p_fin) - 100)
        mask = (df_v["CompaniaSocio"].astype(str).str.strip() == empresa) & (
            ((df_v["VoucherPeriodo"].astype(str).str.strip() >= p_ini) & (df_v["VoucherPeriodo"].astype(str).str.strip() <= p_fin)) |
            ((df_v["VoucherPeriodo"].astype(str).str.strip() >= p_ini_ant) & (df_v["VoucherPeriodo"].astype(str).str.strip() <= p_fin_ant))
        )
        items = set(df_v.loc[mask, "ItemCodigo"].astype(str).str.strip())
        if ctx.get("df_kardex") is not None:
            dk = ctx["df_kardex"]
            mk = (dk["CompaniaSocio"].astype(str).str.strip() == empresa) & (
                ((dk["Periodo"].astype(str).str.strip() >= p_ini) & (dk["Periodo"].astype(str).str.strip() <= p_fin)) |
                ((dk["Periodo"].astype(str).str.strip() >= p_ini_ant) & (dk["Periodo"].astype(str).str.strip() <= p_fin_ant))
            )
            items.update(dk.loc[mk, "Item"].astype(str).str.strip())
        activos = df_m[df_m["Item"].astype(str).str.strip().isin(items)]
        tipos = sorted(activos["TipoVenta"].fillna("SIN CLASIFICAR").astype(str).str.strip().str.upper().unique().tolist())
    else:
        tipos = ["SIN CLASIFICAR"]
    seleccion_tv = st.multiselect("Tipos de Venta que se incluirán en el Excel", tipos, default=tipos, key="excel_tipos_venta")
    exportar_todas = st.checkbox("Exportar todas las tablas disponibles", value=True, key="excel_todas_tablas")
    if exportar_todas:
        seleccion_tablas = list(TABLAS.keys())
        st.caption(f"Se incluirán las {len(TABLAS)} tablas configuradas en el modelo, cuando existan datos para ellas.")
    else:
        seleccion_tablas = st.multiselect("Selecciona las tablas que deseas exportar", list(TABLAS.keys()), default=[], key="excel_tablas")
    top_n = st.selectbox("Cantidad de registros para los rankings", [10, 15, 20, 30], index=0, key="excel_topn")
    if not seleccion_tv:
        st.warning("Selecciona al menos un Tipo de Venta para continuar.")
        return
    if not seleccion_tablas:
        st.info("Selecciona al menos una tabla para generar el archivo.")
        return
    if st.button("Preparar Excel", type="primary", key="btn_preparar_excel"):
        try:
            with st.spinner("Preparando las tablas y aplicando el filtro de Tipo de Venta..."):
                tablas = preparar_tablas(ctx, set(seleccion_tv), set(seleccion_tablas), top_n=top_n)
                if not tablas:
                    st.warning("No se encontraron datos para las tablas seleccionadas con los filtros actuales.")
                    return
                plantilla = Path(__file__).resolve().parent.parent / "Modelos_Tablas_Sistema_Reportes.xlsx"
                datos = _construir_libro(tablas, {"empresa": ctx["empresa"], "p_inicio": ctx["p_inicio"], "p_fin": ctx["p_fin"], "moneda": ctx["moneda"], "tipos_venta": seleccion_tv}, plantilla)
                st.session_state["excel_reporte_generado"] = datos
                st.session_state["excel_reporte_nombre"] = f"Reporte_Tablas_{ctx['empresa']}_{ctx['p_inicio']}_{ctx['p_fin']}_{ctx['moneda']}.xlsx"
                st.session_state["excel_reporte_resumen"] = list(tablas.keys())
        except Exception as exc:
            st.error(f"No se pudo preparar el Excel: {exc}")
    if st.session_state.get("excel_reporte_generado"):
        st.success(f"Excel preparado con {len(st.session_state.get('excel_reporte_resumen', []))} tablas.")
        st.download_button(
            "📥 Descargar libro Excel",
            data=st.session_state["excel_reporte_generado"],
            file_name=st.session_state["excel_reporte_nombre"],
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            key="btn_descargar_excel_integral"
        )
        with st.expander("Tablas incluidas"):
            for nombre in st.session_state.get("excel_reporte_resumen", []):
                st.write(f"• {nombre}")
