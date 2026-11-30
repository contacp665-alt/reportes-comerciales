import pandas as pd
from .config import CTA_IR_PASIVO

SI = {"Y", "S", "SI", "YES", "1"}
PYG = ("6", "7", "8", "9")


def amarre_situacion(maestros):
    a = maestros["Amarre_Cuentas_Estado_Situacion"]
    a = a[a["account"].notna()].drop_duplicates("account").copy()
    a["k"] = [(x, y, z) for x, y, z in zip(a.group01, a.group02, a.group03)]
    return a.set_index("account")["k"]


def maestro_situacion(maestros):
    m = maestros["Maestro_Estado_Situacion"].copy()
    return {(r["Grupo 1"], r["Grupo 2"], r["Grupo 3"]): r for r in m.to_dict("records")}


def saldos_balance(df_p, amarre, ir_memoria=0.0, reglas=()):
    """Saldos del balance por grupo, en su lado natural (activo +debe, pasivo/patrimonio +haber).
    ir_memoria: IR devengado que no esta en la DATA, se abona a la cuenta de IR por pagar.
    reglas: reglas de presentacion vigentes de la empresa (reubicar y compensar).
    Devuelve (Series por clave, Series de cuentas sin amarre, lista de reglas aplicadas)."""
    from . import presentacion as P
    bs = df_p[~df_p.CUENTA.str[0].isin(PYG)]
    por_cta = bs.groupby("CUENTA")["ACUM SOLES"].sum()
    if ir_memoria:
        por_cta[CTA_IR_PASIVO] = por_cta.get(CTA_IR_PASIVO, 0.0) - ir_memoria
    ov, aplicado = P.aplicar_a_cuentas(por_cta, amarre, [r for r in reglas if r["tipo"].startswith("REUBICAR")])
    acc, sin = {}, {}
    for cta, v in por_cta.items():
        kk = ov.get(cta) or amarre.get(cta)
        if kk is None:
            if abs(v) > 0.005:
                sin[cta] = v
            continue
        acc[kk] = acc.get(kk, 0.0) + v
    nat = {kk: (v if kk[0] == "100" else -v) for kk, v in acc.items()}
    aplicado += P.aplicar_compensaciones(nat, por_cta, amarre, [r for r in reglas if r["tipo"] == "COMPENSAR"])
    return pd.Series(nat, dtype=float), pd.Series(sin, dtype=float), aplicado


def resultado_pyg(df_p, ir_memoria=0.0):
    """Resultado del ejercicio segun la DATA (-suma de cuentas 6-9) menos el IR devengado en memoria."""
    return -float(df_p[df_p.CUENTA.str[0].isin(PYG)]["ACUM SOLES"].sum()) - ir_memoria


def aplicar_saldo_inverso(vals, maestro):
    """Si un grupo marcado como Saldo Inverso queda con signo contrario, pasa a su grupo inverso."""
    out = {}
    for k, v in vals.items():
        fila = maestro.get(k, {})
        inv = fila.get("Saldo Inverso")
        if isinstance(inv, str) and inv.strip().upper() in SI and v < 0:
            rg = (fila["Grupo 1.1"], fila["Grupo 2.1"], fila["Grupo 3.1"])
            out[rg] = out.get(rg, 0.0) - v
        else:
            out[k] = out.get(k, 0.0) + v
    return pd.Series(out)
