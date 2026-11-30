import pandas as pd
from .config import IR_TASA, PREFIJO_IR_RESULTADOS


def clave(g1, g2, g3):
    return (str(g1), str(g2), str(g3))


def amarre_resultados(maestros):
    a = maestros["Amarre_Cuentas_Resultados"]
    a = a[a["account"].notna()].drop_duplicates("account").copy()
    a["k"] = [clave(x, y, z) for x, y, z in zip(a.group01, a.group02, a.group03)]
    g = maestros["Maestro_Grupos_Resultados"]
    etiquetas = {clave(r.Group01, r.Group02, r.Group03): r.LocalName for r in g.itertuples()}
    return a.set_index("account")["k"], etiquetas


def seccion(k):
    g1, g2, _ = k
    if g1 == "100":
        return "VENTAS"
    if g1 == "200":
        return "COSTO"
    if g1 == "300":
        return {"010": "ADM", "020": "VTA", "030": "OTROS_ING"}.get(g2, "OTROS")
    if g1 == "400":
        return {"010": "ING_FIN", "020": "GAST_FIN", "030": "DC"}.get(g2, "FIN")
    return "IR_PART"


def periodo(df, emp, anio, mes):
    return df[(df.E == emp) & (df.YEAR == str(anio)) & (df.MES == f"{int(mes):02d}")]


def lineas_resultado(df_p, amarre, col="ACUM SOLES"):
    """Valor en signo de reporte (ingresos +, costos y gastos -) por clave de grupo.
    Excluye el grupo 500 (participaciones e IR): el IR se determina aparte."""
    k = df_p["CUENTA"].map(amarre)
    s = (-df_p[col]).groupby(k).sum()
    return s[[i for i in s.index if i[0] != "500"]]


def utilidad_antes_ir(lineas):
    return float(lineas.sum())


def impuesto_renta(df_p, uai, mes, tasa=IR_TASA):
    """IR (positivo = gasto). Devuelve (monto, origen, en_memoria).
    - Hay asientos 88 en la DATA (diciembre o inyeccion manual): se respetan.
    - Enero-noviembre sin asientos: tasa x UAI si hay utilidad, 0 si hay perdida (devengo en memoria)."""
    real = float(df_p[df_p.CUENTA.str.startswith(PREFIJO_IR_RESULTADOS)]["ACUM SOLES"].sum())
    if abs(real) > 0.005:
        return real, "DATA (cuentas 88)", False
    if int(mes) == 12:
        return 0.0, "DATA (diciembre sin cuentas 88)", False
    return (tasa * uai if uai > 0 else 0.0), f"{tasa:.1%} x UAI (en memoria)", True
