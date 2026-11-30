"""Reglas compartidas de reconocimiento de ventas según despacho Kardex.

La regla replica el criterio ya utilizado por el módulo Kardex: cuando el
Kardex registra un despacho parcial, se reconoce la parte proporcional de la
facturación; cuando el despacho alcanza o supera lo facturado, se reconoce el
importe completo de la factura.
"""
import numpy as np
import pandas as pd


def ventas_reconocidas(cant_kardex, cant_ventas, ventas_facturadas):
    """Devuelve ventas reconocidas con la misma condición del cruce Kardex."""
    ck = pd.to_numeric(cant_kardex, errors="coerce").fillna(0.0)
    cv = pd.to_numeric(cant_ventas, errors="coerce").fillna(0.0)
    vf = pd.to_numeric(ventas_facturadas, errors="coerce").fillna(0.0)
    desp_abs = ck.abs()
    parcial = (ck <= 0) & (cv > 0) & (desp_abs < cv)
    unitario = np.where(cv > 0, vf / cv.replace(0, np.nan), 0.0)
    unitario = np.nan_to_num(unitario, nan=0.0, posinf=0.0, neginf=0.0)
    reconocido = np.where(ck == 0, 0.0, np.where(parcial, unitario * desp_abs, vf))
    return pd.Series(reconocido, index=ck.index, dtype="float64")


def prorratear_ventas_mensuales(
    kardex_mensual,
    ventas_documento,
    claves=("Doc_Cruce", "Item"),
    col_cantidad_kardex="Cant_Kardex",
    col_cantidad_ventas="Cant_Ventas",
    col_venta_facturada="Ventas_Facturadas",
    col_costo="Costo",
):
    """Distribuye la venta reconocida de cada documento/ítem entre sus meses.

    El total reconocido por documento/ítem conserva la regla del módulo Kardex.
    La distribución mensual se pondera por las unidades despachadas de cada
    mes y, por tanto, la suma de los meses nunca supera la venta reconocida.
    """
    if kardex_mensual is None or kardex_mensual.empty:
        return pd.DataFrame()
    base = kardex_mensual.copy()
    ventas = ventas_documento.copy() if ventas_documento is not None else pd.DataFrame()
    if ventas.empty:
        ventas = pd.DataFrame(columns=list(claves) + [col_cantidad_ventas, col_venta_facturada])
    else:
        ventas = ventas.groupby(list(claves), as_index=False, dropna=False).agg(
            **{
                col_cantidad_ventas: (col_cantidad_ventas, "sum"),
                col_venta_facturada: (col_venta_facturada, "sum"),
            }
        )
    base = base.merge(ventas, on=list(claves), how="left")
    for col in [col_cantidad_kardex, col_cantidad_ventas, col_venta_facturada, col_costo]:
        if col in base.columns:
            base[col] = pd.to_numeric(base[col], errors="coerce").fillna(0.0)
    total_doc = base.groupby(list(claves), dropna=False)[col_cantidad_kardex].transform("sum")
    abs_total_mes = base.groupby(list(claves), dropna=False)[col_cantidad_kardex].transform(lambda s: s.abs().sum())
    venta_rec_doc = ventas_reconocidas(total_doc, base[col_cantidad_ventas], base[col_venta_facturada])
    peso_mes = np.where(abs_total_mes > 0, base[col_cantidad_kardex].abs() / abs_total_mes, 0.0)
    base["Ventas"] = venta_rec_doc.to_numpy() * peso_mes
    base["Utilidad"] = base["Ventas"] - base[col_costo]
    base["Unidades_Despachadas"] = base[col_cantidad_kardex].abs()
    return base
