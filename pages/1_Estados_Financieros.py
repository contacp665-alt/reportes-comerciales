"""Estados financieros del grupo: combinado e individuales (soles) + descargas para gerencia y bancos.

Esta pagina es independiente de los archivos de ventas del panel principal: tiene su propia carga
(DATA contable, Maestros y Libro de eliminaciones). Los archivos se procesan en memoria; no se guardan en disco
ni en GitHub.
"""
import hashlib
import hmac
import inspect

import pandas as pd
import streamlit as st

st.set_page_config(page_title="Estados Financieros", page_icon="📑", layout="wide")

# Archivos que deben estar subidos y actualizados juntos (se sube la carpeta completa, no archivos sueltos).
ARCHIVOS_EEFF = [
    "pages/1_Estados_Financieros.py",
    "modulos/eeff/__init__.py", "modulos/eeff/config.py", "modulos/eeff/cargas.py", "modulos/eeff/resultados.py",
    "modulos/eeff/situacion.py", "modulos/eeff/presentacion.py", "modulos/eeff/empresa.py", "modulos/eeff/eliminaciones.py",
    "modulos/eeff/jerarquia.py", "modulos/eeff/combinado.py", "modulos/eeff/bancos.py", "modulos/eeff/excel.py",
    "modulos/eeff/redondeo.py", "modulos/eeff/individual.py", "modulos/eeff/individual_excel.py",
    "modulos/eeff/lineas_negocio.py", "modulos/eeff/servicio.py", "modulos/eeff/tablas.py",
]

try:
    from modulos.eeff import config as C
    from modulos.eeff import servicio as S
    from modulos.eeff import tablas as T

    _problema = None
    if ("lineas_bytes" not in inspect.signature(S.calcular).parameters
            or not hasattr(S, "excel_individual") or not hasattr(T, "df_lineas")):
        _problema = "hay archivos de la carpeta modulos/eeff/ con una versión anterior a la de esta página"
except Exception as exc:  # noqa: BLE001 - se explica al usuario en lugar de mostrar el traceback
    _problema = f"no se pudo cargar el módulo ({type(exc).__name__}: {exc})"

if _problema:
    st.title("📑 ESTADOS FINANCIEROS DEL GRUPO")
    st.error(
        f"⚠️ Versión incompleta: {_problema}.\n\n"
        "**Qué hacer:** en GitHub sube/reemplaza **todos** estos archivos (arrastra las carpetas completas `pages/` y `modulos/eeff/`) "
        "y luego en Streamlit Cloud usa *Manage app → Reboot app*."
    )
    st.code("\n".join(ARCHIVOS_EEFF), language="text")
    st.stop()
st.title("📑 ESTADOS FINANCIEROS DEL GRUPO")
st.caption("Balance y Estado de Resultados individuales y combinados (soles). Comparativo: acumulado al mes vs. mismo mes del año anterior.")
st.markdown("---")

NOMBRES = {"CP": "CP – Copellantas", "IS": "IS – Industrial El Sol", "RS": "RS – Reencauchadora El Sol",
           "TH": "TH – TH Corp", "TS": "TS – Tire Sol", "TTS": "TTS – Truck Tire Service", "COMBINADO": "COMBINADO – Grupo"}


# ----------------------------------------------------------------------------- acceso
def _clave_configurada():
    try:
        return st.secrets.get("EEFF_PASSWORD")
    except Exception:
        return None


clave = _clave_configurada()
if clave:
    ingreso = st.sidebar.text_input("🔒 Contraseña de Estados Financieros", type="password", key="eeff_password")
    if not ingreso or not hmac.compare_digest(ingreso.encode(), str(clave).encode()):
        st.info("Ingresa la contraseña en la barra lateral para continuar.")
        st.stop()
else:
    st.sidebar.warning(
        "⚠️ Esta página no tiene contraseña. Información financiera sensible: configura `EEFF_PASSWORD` en "
        "*Settings → Secrets* o restringe quién puede ver la app."
    )


# ----------------------------------------------------------------------------- cache
@st.cache_data(show_spinner="Leyendo la DATA contable...")
def _leer_data(contenido: bytes, nombre: str):
    return S.leer_data_bytes(contenido, nombre)


@st.cache_data(show_spinner="Calculando estados financieros...")
def _calcular(contenido: bytes, nombre: str, maestro: bytes, libro: bytes, anio: int, mes: int, lineas: bytes = b""):
    return S.calcular(_leer_data(contenido, nombre), maestro, libro, anio, mes, lineas or None)


def _mostrar(df, alto=None):
    """Tabla con totales resaltados. 'tipo' define el estilo y no se muestra."""
    tipos = df["tipo"].tolist()
    vista = df.drop(columns="tipo").reset_index(drop=True)
    numericas = [c for c in vista.columns if c != "Concepto"]

    def estilo(fila):
        t = tipos[fila.name]
        if t in ("total", "seccion"):
            return ["font-weight: bold; background-color: rgba(31, 56, 100, 0.15)"] * len(fila)
        if t == "rubro":
            return ["font-weight: bold"] * len(fila)
        if t == "control":
            return ["font-style: italic"] * len(fila)
        return [""] * len(fila)

    sty = vista.style.format({c: "{:,.0f}" for c in numericas}, na_rep="").apply(estilo, axis=1)
    kw = {"height": alto} if alto else {}
    st.dataframe(sty, use_container_width=True, hide_index=True, **kw)


# ----------------------------------------------------------------------------- carga
st.sidebar.header("📂 ARCHIVOS CONTABLES")
up_data = st.sidebar.file_uploader("DATA contable de las 6 empresas (.xlsx / .parquet)", type=["xlsx", "parquet"], key="eeff_data")
up_mae = st.sidebar.file_uploader("Maestros (.xlsx)", type=["xlsx"], key="eeff_maestro")
up_lib = st.sidebar.file_uploader("Libro de eliminaciones (.xlsx)", type=["xlsx"], key="eeff_libro")
up_lin = st.sidebar.file_uploader("Líneas de negocio – IS, RS, TS (.xlsx, opcional)", type=["xlsx"], key="eeff_lineas",
                                  help="Ventas y costo de ventas por línea, ACUMULADO al mes que elijas. Una hoja por empresa (IS, RS, TS). "
                                       "Súbelo actualizado cada mes: el archivo no trae periodo.")
st.sidebar.caption("Los archivos se procesan en memoria y no se almacenan.")

if not (up_data and up_mae and up_lib):
    st.info("👋 Sube la **DATA contable**, los **Maestros** y el **Libro de eliminaciones** en la barra lateral para generar los estados financieros.")
    st.stop()

error_proceso = None
try:
    b_data, b_mae, b_lib = up_data.getvalue(), up_mae.getvalue(), up_lib.getvalue()
    b_lin = up_lin.getvalue() if up_lin else b""
    df = _leer_data(b_data, up_data.name)
    per = S.periodos(df)
    completos = per[per.completo]
    if completos.empty:
        raise ValueError("Ningún periodo de la DATA trae las 6 empresas. Revisa el archivo.")

    st.sidebar.header("🎛️ PERIODO")
    anios = sorted(completos.anio.unique().tolist())
    anio = st.sidebar.selectbox("Año:", anios, index=len(anios) - 1, key="eeff_anio")
    meses = sorted(completos[completos.anio == anio].mes.tolist())
    mes = st.sidebar.selectbox("Mes (acumulado al cierre):", meses, index=len(meses) - 1, key="eeff_mes",
                               format_func=lambda m: f"{m:02d}")
    incompletos = per[(per.anio == anio) & (~per.completo)]
    if not incompletos.empty:
        st.sidebar.caption("Meses omitidos por DATA incompleta: " + ", ".join(f"{m:02d}" for m in incompletos.mes))

    res = _calcular(b_data, up_data.name, b_mae, b_lib, int(anio), int(mes), b_lin)
except Exception as e:  # noqa: BLE001 - se informa al usuario y se detiene la pagina
    error_proceso = e
if error_proceso is not None:
    st.error(f"❌ No se pudieron procesar los archivos: {error_proceso}")
    st.stop()

# ----------------------------------------------------------------------------- resumen
r = res.combinado
cont = pd.Series([v["estado"] for v in res.validaciones]).value_counts()
comb = res.estados["COMBINADO"]
act = sum(v for k, v in comb.bg_a.items() if k[0] == "100")
un = sum(comb.gp_a.values()) - comb.ir_a
c1, c2, c3, c4 = st.columns(4)
c1.metric("Total activo combinado", f"S/ {act:,.0f}")
c2.metric("Utilidad neta combinada", f"S/ {un:,.0f}")
c3.metric("Errores", int(cont.get("ERROR", 0)))
c4.metric("Alertas", int(cont.get("ALERTA", 0)))
if cont.get("ERROR", 0):
    st.error("Hay controles en ERROR: no uses los reportes hasta corregirlos (pestaña Validaciones).")
elif cont.get("ALERTA", 0):
    st.warning("Hay alertas por revisar en la pestaña Validaciones.")
else:
    st.success("Controles OK: los estados cuadran.")
if res.faltantes:
    st.warning("Sin DATA en el periodo para: " + ", ".join(res.faltantes))

pestanas = st.tabs(["📊 Combinado", "🏢 Individual", "📎 Anexos", "✅ Validaciones y eliminaciones", "⬇️ Descargas"])

# ----------------------------------------------------------------------------- combinado
with pestanas[0]:
    t_bg, t_gp, t_det = st.tabs(["Balance General", "Estado de Resultados", "Detalle por empresa y eliminaciones"])
    with t_bg:
        _mostrar(T.df_bg(comb), alto=620)
    with t_gp:
        _mostrar(T.df_gp(comb))
        st.caption("El IR combinado es la suma de los IR individuales.")
    with t_det:
        _mostrar(T.df_gp_combinado(r), alto=620)

# ----------------------------------------------------------------------------- individual
with pestanas[1]:
    opciones = [e for e in C.ORDEN if e in res.estados]
    ent = st.selectbox("Empresa:", opciones, format_func=lambda x: NOMBRES.get(x, x), key="eeff_ind")
    e = res.estados[ent]
    t1, t2, t3, t4 = st.tabs(["Balance General", "Estado de Resultados", "Líneas de negocio", "Validaciones de la empresa"])
    with t1:
        _mostrar(T.df_bg(e), alto=620)
    with t2:
        _mostrar(T.df_gp(e))
    with t3:
        dl = T.df_lineas(res.individuales[ent])
        if dl is not None:
            _mostrar(dl)
            st.caption("Ventas y costo según el archivo de líneas; gastos, otros ingresos, financieros y diferencia de cambio proporcional a ventas; "
                       "IR proporcional a la utilidad antes de impuestos.")
        elif ent in ("IS", "RS", "TS"):
            st.info("Sube el archivo de **Líneas de negocio** (acumulado al mes elegido) en la barra lateral para ver el estado por línea.")
        else:
            st.info(f"{ent} aún no tiene reparto por línea de negocio: requiere su cuadro de distribución (pendiente de incorporar).")
    with t4:
        vi = T.df_validaciones(res.individuales[ent].validaciones)
        st.dataframe(vi.style.format({"Valor": "{:,.2f}"}, na_rep=""), use_container_width=True, hide_index=True)
    reglas = [x for x in r.reglas if x["empresa"] in (ent, "*")]
    if reglas:
        with st.expander(f"Reglas de presentación aplicadas a {ent}"):
            st.dataframe(pd.DataFrame(reglas)[["tipo", "origen", "contra", "destino", "etiqueta", "nota"]],
                         use_container_width=True, hide_index=True)

# ----------------------------------------------------------------------------- anexos
with pestanas[2]:
    ent_a = st.selectbox("Entidad:", ["COMBINADO"] + [x for x in C.ORDEN if x in res.estados],
                         format_func=lambda x: NOMBRES.get(x, x), key="eeff_anexo")
    ea = res.estados[ent_a]
    a1, a2 = st.tabs(["Anexo del Balance General", "Anexo del Estado de Resultados"])
    with a1:
        _mostrar(T.df_anexo_bg(ea), alto=620)
    with a2:
        _mostrar(T.df_anexo_gp(ea), alto=620)

# ----------------------------------------------------------------------------- validaciones
with pestanas[3]:
    dv = T.df_validaciones(res.validaciones)
    filtro = st.multiselect("Estados a mostrar:", ["ERROR", "ALERTA", "INFO", "OK"], default=["ERROR", "ALERTA", "INFO"], key="eeff_filtro")
    vista = dv[dv.Estado.isin(filtro)] if filtro else dv
    st.dataframe(vista.style.format({"Valor": "{:,.2f}"}, na_rep=""), use_container_width=True, hide_index=True)
    st.caption("OK = cuadra · INFO = tratamiento conocido · ALERTA = revisar · ERROR = no usar el reporte hasta corregir.")
    lib = r.libro
    if lib is not None and not lib.empty:
        with st.expander("Libro de eliminaciones (periodo actual)"):
            x = lib[(lib.anio == int(anio)) & (lib.mes == int(mes))]
            st.dataframe(x[["lado", "empresa", "contraparte", "cuenta", "cuenta_rec", "monto"]], use_container_width=True, hide_index=True)

# ----------------------------------------------------------------------------- descargas
def _reiniciar_si_cambia(firma):
    """Los archivos generados se conservan en la sesion mientras no cambien los insumos ni el periodo."""
    if st.session_state.get("eeff_dl_clave") != firma:
        st.session_state["eeff_dl"] = {}
        st.session_state["eeff_dl_clave"] = firma
    return st.session_state["eeff_dl"]


with pestanas[4]:
    firma = hashlib.sha256(b_data + b_mae + b_lib + b_lin).hexdigest()[:16] + f"-{anio}-{mes}"
    cache = _reiniciar_si_cambia(firma)
    mime = S.MIME_XLSX

    st.subheader("Reporte gerencial")
    st.caption("Combinado: B.G., G.P. por empresa con eliminaciones, Anexo BG, Eliminaciones, Validaciones y Reglas. "
               "Individual: B.G. y G.P. a 4 periodos con %, Líneas función (IS, RS, TS), Anexos y Validaciones. Todo en soles enteros, con fórmulas.")
    tipo = st.radio("Tipo de reporte:", ["Combinado", "Individual"], horizontal=True, key="eeff_tipo")
    if tipo == "Combinado":
        if st.button("Generar Excel gerencial del combinado", key="eeff_btn_ger"):
            cache["gerencial"] = (f"Combinado_{anio}_{mes:02d}.xlsx", S.excel_gerencial(res), mime)
    else:
        emp_ind = st.multiselect("Empresas:", [x for x in C.ORDEN if x in res.individuales], default=[x for x in C.ORDEN if x in res.individuales][:1],
                                 format_func=lambda x: NOMBRES.get(x, x), key="eeff_emp_ger")
        if st.button("Generar Excel individual", key="eeff_btn_ind", disabled=not emp_ind):
            if len(emp_ind) == 1:
                nombre, datos = S.excel_individual(res, emp_ind[0])
                cache["gerencial"] = (nombre, datos, mime)
            else:
                cache["gerencial"] = (f"EEFF_individuales_{anio}_{mes:02d}.zip", S.zip_individuales(res, emp_ind), "application/zip")
    if "gerencial" in cache:
        nombre, datos, mt = cache["gerencial"]
        st.download_button(f"📥 Descargar {nombre}", datos, file_name=nombre, mime=mt, key="eeff_dl_ger")

    st.markdown("---")
    st.subheader("Reportes para bancos (soles)")
    st.caption("B.G. y G.P. por función con sus anexos. Individual y combinado.")
    ents = st.multiselect("Entidades:", ["COMBINADO"] + [x for x in C.ORDEN if x in res.estados], default=["COMBINADO"],
                          format_func=lambda x: NOMBRES.get(x, x), key="eeff_ents")
    mod = st.radio("Modalidad:", ["comparativo", "acumulado", "ambas"], horizontal=True, key="eeff_mod",
                   format_func={"comparativo": "Comparativo (vs. año anterior)", "acumulado": "Solo acumulado al mes", "ambas": "Ambas"}.get)
    mods = ("acumulado", "comparativo") if mod == "ambas" else (mod,)
    if st.button("Generar reportes para bancos", key="eeff_btn_banco", disabled=not ents):
        if len(ents) == 1 and len(mods) == 1:
            nombre, datos = S.excel_banco(res, ents[0], mods[0])
            cache["banco"] = (nombre, datos, mime)
        else:
            cache["banco"] = (f"Bancos_{anio}_{mes:02d}.zip", S.zip_bancos(res, ents, mods), "application/zip")
    if "banco" in cache:
        nombre, datos, mt = cache["banco"]
        st.download_button(f"📥 Descargar {nombre}", datos, file_name=nombre, mime=mt, key="eeff_dl_banco")
    st.caption("Los archivos traen fórmulas; Excel las calcula al abrirlos.")
