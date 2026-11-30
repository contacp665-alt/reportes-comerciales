import hashlib
import io
import streamlit as st
import pandas as pd
import numpy as np
import importlib
from modulos import (
    ventas_categorias, rankings, kardex, resumen_anual,
    produccion_rentabilidad, informe_pdf, exportador_excel
)

for modulo in [ventas_categorias, rankings, kardex, resumen_anual,
               produccion_rentabilidad, informe_pdf, exportador_excel]:
    importlib.reload(modulo)

st.set_page_config(page_title="Sistema de Reportes Contables", page_icon="📊", layout="wide")
st.title("⚙️ PANEL INTERACTIVO DE CONTROL DE GESTIÓN")
st.markdown("---")

MODULOS_ACTIVOS = {
    "📊 Ventas por Categorías": ventas_categorias.render,
    "🏆 Top Productos y Clientes": rankings.render,
    "📦 Kardex y Rentabilidad": kardex.render,
    "📈 Resumen Anual Mensual": resumen_anual.render,
    "⚙️ Producción vs. Costo vs. Venta": produccion_rentabilidad.render,
    "📄 Informe Gerencial PDF": informe_pdf.render,
    "📤 Exportar Tablas a Excel": exportador_excel.render,
}


@st.cache_data(show_spinner="Cargando archivo en memoria...")
def leer_archivo_contenido(contenido: bytes, extension: str, identidad: str):
    """Lee desde bytes; la caché queda ligada al contenido exacto del archivo."""
    buffer = io.BytesIO(contenido)
    if extension.lower() == "parquet":
        return pd.read_parquet(buffer)
    return pd.read_excel(buffer, dtype=str)


def cargar_subida(uploaded, etiqueta):
    if uploaded is None:
        return None
    contenido = uploaded.getvalue()
    extension = uploaded.name.rsplit(".", 1)[-1].lower()
    identidad = hashlib.sha256(contenido).hexdigest()
    df = leer_archivo_contenido(contenido, extension, identidad)
    st.session_state[f"archivo_{etiqueta}_hash"] = identidad
    st.session_state[f"archivo_{etiqueta}_df"] = df
    return df


# 1. CARGA CENTRALIZADA: cada archivo se carga una sola vez y se comparte por contexto.
st.sidebar.header("📂 1. ARCHIVOS BASE")
uploaded_ventas = st.sidebar.file_uploader("Ventas Histórico (.parquet / .xlsx)", type=["parquet", "xlsx"], key="base_ventas")
uploaded_tc = st.sidebar.file_uploader("Tipo de Cambio (.xlsx / .parquet)", type=["xlsx", "parquet"], key="base_tc")
uploaded_maestro = st.sidebar.file_uploader("Maestro de Ítems (.xlsx / .parquet)", type=["xlsx", "parquet"], key="base_maestro")
uploaded_kardex = st.sidebar.file_uploader("Kardex (.parquet / .xlsx)", type=["parquet", "xlsx"], key="base_kardex")

st.sidebar.header("🎛️ 2. FILTROS GLOBALES")
empresa = st.sidebar.selectbox(
    "Empresa:",
    [("TS (02000000)", "02000000"), ("IS (03000000)", "03000000"), ("RS (01000000)", "01000000")],
    format_func=lambda x: x[0]
)[1]
moneda = st.sidebar.selectbox("Moneda de Expresión:", ["SOLES", "DÓLARES"])
p_inicio = st.sidebar.text_input("Periodo Inicio (AAAAMM):", value="202601")
p_fin = st.sidebar.text_input("Periodo Fin (AAAAMM):", value="202601")

if uploaded_ventas and uploaded_tc and uploaded_maestro:
    try:
        df_ventas = cargar_subida(uploaded_ventas, "ventas")
        df_tc = cargar_subida(uploaded_tc, "tc")
        df_maestro = cargar_subida(uploaded_maestro, "maestro")
        df_kardex = cargar_subida(uploaded_kardex, "kardex") if uploaded_kardex else st.session_state.get("archivo_kardex_df")

        # Normalización original del sistema: se mantienen las claves y reglas existentes.
        df_ventas["VoucherPeriodo"] = df_ventas["VoucherPeriodo"].astype(str).str.strip()
        df_ventas["ItemCodigo"] = df_ventas["ItemCodigo"].astype(str).str.strip()
        df_maestro["Item"] = df_maestro["Item"].astype(str).str.strip()
        # En el Maestro recibido, ItemTipo es el texto descriptivo del artículo.
        # Se expone como Descripcion para los módulos que ya contemplan ese campo.
        if "Descripcion" not in df_maestro.columns and "ItemTipo" in df_maestro.columns:
            df_maestro["Descripcion"] = df_maestro["ItemTipo"].fillna("").astype(str).str.strip()
        df_ventas["Fecha_Clave_Busqueda"] = df_ventas["FechaDocumento"].astype(str).str.slice(0, 10).str.strip()
        df_tc["Fecha_Clave_Busqueda"] = df_tc["Fecha"].astype(str).str.slice(0, 10).str.strip()
        df_tc["Oficial Venta"] = pd.to_numeric(df_tc["Oficial Venta"], errors="coerce")

        df_filtrado = df_ventas[
            (df_ventas["CompaniaSocio"] == empresa) &
            (df_ventas["VoucherPeriodo"] >= str(p_inicio)) &
            (df_ventas["VoucherPeriodo"] <= str(p_fin))
        ].copy()

        if df_filtrado.empty:
            st.warning(f"⚠️ No se encontraron transacciones para la empresa en el rango {p_inicio} - {p_fin}.")
        else:
            df_cruces = pd.merge(df_filtrado, df_tc[["Fecha_Clave_Busqueda", "Oficial Venta"]], on="Fecha_Clave_Busqueda", how="left")
            df_cruces["Oficial Venta"] = df_cruces["Oficial Venta"].ffill()
            cols_maestro_ventas = [c for c in ["Item", "Tipo_Categoria", "Marca_Descripcion", "Descripcion"] if c in df_maestro.columns]
            df_final = pd.merge(
                df_cruces,
                df_maestro[cols_maestro_ventas],
                left_on="ItemCodigo", right_on="Item", how="left"
            )
            df_final["Tipo_Categoria"] = df_final["Tipo_Categoria"].fillna("SIN CATEGORÍA").str.strip()
            df_final["Marca_Descripcion"] = df_final["Marca_Descripcion"].fillna("SIN MARCA").str.strip()
            df_final["Monto"] = pd.to_numeric(df_final["Monto"], errors="coerce").fillna(0)
            df_final["CantidadPedida"] = pd.to_numeric(df_final["CantidadPedida"], errors="coerce").fillna(0)

            cond_ex_sol = (moneda == "SOLES") & (df_final["MonedaDocumento"] == "EX")
            cond_lo_dol = (moneda == "DÓLARES") & (df_final["MonedaDocumento"] == "LO")
            df_final["Monto_Convertido"] = np.where(
                cond_ex_sol, df_final["Monto"] * df_final["Oficial Venta"],
                np.where(cond_lo_dol, df_final["Monto"] / df_final["Oficial Venta"], df_final["Monto"])
            )

            if df_kardex is not None:
                # Solo normaliza llaves; cada módulo conserva su clasificación y filtros propios.
                for col in ["CompaniaSocio", "Periodo", "TransaccionCodigo", "Item"]:
                    if col in df_kardex.columns:
                        df_kardex[col] = df_kardex[col].astype(str).str.strip()
                if "TransaccionCodigo" in df_kardex.columns:
                    df_kardex["TransaccionCodigo"] = df_kardex["TransaccionCodigo"].str.upper()

            contexto = {
                "df_final": df_final,
                "df_ventas": df_ventas,
                "df_tc": df_tc,
                "df_maestro": df_maestro,
                "df_kardex": df_kardex,
                "empresa": empresa,
                "moneda": moneda,
                "p_inicio": p_inicio,
                "p_fin": p_fin,
            }
            pestanas = st.tabs(list(MODULOS_ACTIVOS.keys()))
            for pestana, funcion_render in zip(pestanas, MODULOS_ACTIVOS.values()):
                with pestana:
                    funcion_render(contexto)
    except Exception as e:
        st.error(f"❌ Ocurrió un inconveniente al procesar las estructuras: {e}")
else:
    st.info("👋 Sube los tres archivos base (Ventas Histórico, Tipo de Cambio y Maestro de Ítems) para activar el sistema. El Kardex es necesario para los módulos de costos y producción.")
