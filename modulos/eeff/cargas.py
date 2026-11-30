import re
import openpyxl
import pandas as pd
from .config import EMPRESAS, NOMBRES_VENDEDOR

NUM = ["ACUM DOLARES", "ACUM SOLES", "MES SOLES", "MES DOLARES"]


REQUERIDAS = ["EMPRESA", "YEAR", "MES", "CUENTA", "ACUM SOLES", "MES SOLES", "ACUM DOLARES", "MES DOLARES"]


def normalizar_data(df):
    """Tipos y claves de la DATA (sirve para xlsx y parquet). Falla con un mensaje claro si faltan columnas."""
    df = df.copy()
    df.columns = [str(c).strip() for c in df.columns]
    faltan = [c for c in REQUERIDAS if c not in df.columns]
    if faltan:
        raise ValueError("La DATA no tiene las columnas: " + ", ".join(faltan))
    for c in NUM:
        df[c] = pd.to_numeric(df[c], errors="coerce").fillna(0.0)
    df["EMPRESA"] = df["EMPRESA"].astype(str).str.strip().str.replace(r"\.0$", "", regex=True).str.zfill(8)
    df["CUENTA"] = df["CUENTA"].astype(str).str.strip().str.replace(r"\.0$", "", regex=True)
    df["YEAR"] = df["YEAR"].astype(str).str.strip().str.replace(r"\.0$", "", regex=True)
    df["MES"] = df["MES"].astype(str).str.strip().str.replace(r"\.0$", "", regex=True).str.zfill(2)
    df["E"] = df["EMPRESA"].map(EMPRESAS)
    return df


def leer_data(ruta):
    """ruta: ruta o archivo en memoria (BytesIO). .parquet o .xlsx."""
    if str(getattr(ruta, "name", ruta)).lower().endswith(".parquet"):
        return normalizar_data(pd.read_parquet(ruta))
    return normalizar_data(pd.read_excel(ruta, sheet_name=0, dtype=str))


def leer_maestros(ruta):
    nombres = ["Maestro_Estado_Situacion", "Amarre_Cuentas_Estado_Situacion",
               "Maestro_Grupos_Resultados", "Amarre_Cuentas_Resultados"]
    m = {n: pd.read_excel(ruta, sheet_name=n, dtype=str) for n in nombres}
    with pd.ExcelFile(ruta) as xf:
        if "Presentacion" in xf.sheet_names:
            m["Presentacion"] = pd.read_excel(xf, sheet_name="Presentacion", dtype=str).fillna("")
    for n, d in m.items():
        d.columns = [str(c).strip() for c in d.columns]
    return m


def _cta(v):
    if v is None:
        return None
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return str(v).strip()


def leer_libro(ruta):
    """Libro de eliminaciones -> DataFrame largo.
    columnas: lado(compra|venta), empresa (sigla), contraparte, cuenta, cuenta_rec, anio, mes, monto, fila"""
    ws = openpyxl.load_workbook(ruta, data_only=True).worksheets[0]
    hdr = [ws.cell(1, c).value for c in range(1, 13)]

    def per(h):
        m = re.search(r"(\d{4})\s*\((\d{1,2})\)", str(h))
        if not m:
            raise ValueError(f"Encabezado de periodo no reconocido en el libro: {h!r}")
        return int(m[1]), int(m[2])

    pc = {per(hdr[4]): 5, per(hdr[5]): 6}      # E,F  compras/gastos
    pv = {per(hdr[10]): 11, per(hdr[11]): 12}  # K,L  ventas
    filas = []
    for r in range(2, ws.max_row + 1):
        c = ws.cell(r, 3).value
        if isinstance(c, str) and "TOTAL" in c.upper():
            break
        comp, cta = ws.cell(r, 1).value, _cta(c)
        if comp and cta:
            vend = NOMBRES_VENDEDOR.get(str(ws.cell(r, 2).value).strip().upper(), str(ws.cell(r, 2).value))
            for (a, m), col in pc.items():
                filas.append(dict(lado="compra", empresa=EMPRESAS.get(str(comp).strip(), str(comp)), contraparte=vend,
                                  cuenta=cta, cuenta_rec=_cta(ws.cell(r, 4).value) or cta, anio=a, mes=m,
                                  monto=float(ws.cell(r, col).value or 0), fila=r))
        vend2, cv = ws.cell(r, 8).value, _cta(ws.cell(r, 10).value)
        if vend2 and cv:
            for (a, m), col in pv.items():
                filas.append(dict(lado="venta", empresa=EMPRESAS.get(str(vend2).strip(), str(vend2)), contraparte=ws.cell(r, 9).value,
                                  cuenta=cv, cuenta_rec=cv, anio=a, mes=m,
                                  monto=float(ws.cell(r, col).value or 0), fila=r))
    return pd.DataFrame(filas)
