import pandas as pd
from . import config as C
from .config import (CTAS_CXC_VINC, CTAS_CXP_VINC, CTAS_DIVIDENDOS, CTAS_ANTICIPOS_RELAC,
                     ELIM_REGLAS, TOL_ELIM)


def libro_periodo(libro, anio, mes):
    if libro is None or libro.empty:
        return libro
    return libro[(libro.anio == anio) & (libro.mes == int(mes))]


def efecto_resultados(libro_p, amarre):
    """Ajuste (en signo de reporte) a SUMAR a la suma de las empresas.
    compras/gastos se llevan por la cuenta reclasificada; ventas por su cuenta de ingreso."""
    if libro_p is None or libro_p.empty:
        return pd.Series(dtype=float), []
    d = libro_p.copy()
    d["k"] = [amarre.get(c if lado == "venta" else cr) for c, cr, lado in zip(d.cuenta, d.cuenta_rec, d.lado)]
    sin = d[d.k.isna() & (d.monto.abs() > 0.005)]
    s = d.dropna(subset=["k"]).groupby("k")["monto"].sum()
    return s, [(r.cuenta_rec, r.monto) for r in sin.itertuples()]


def validar_libro(libro_p, df, anio, mes, amarre, provisional=False):
    """Validaciones del libro. Cada una: dict(grupo, check, detalle, valor, estado)."""
    v = []
    if libro_p is None or libro_p.empty:
        return [dict(grupo="Libro", check="Libro de eliminaciones", detalle=f"Sin datos para {anio}-{int(mes):02d}", valor=None, estado="ALERTA")]
    c, ve = libro_p[libro_p.lado == "compra"], libro_p[libro_p.lado == "venta"]
    dif = round(c.monto.sum() + ve.monto.sum(), 2)
    v.append(dict(grupo="Libro", check="Compras/gastos = ventas (total)", detalle=f"compras {c.monto.sum():,.2f} / ventas {-ve.monto.sum():,.2f}",
                  valor=dif, estado="OK" if abs(dif) <= TOL_ELIM else ("INFO" if provisional else "ERROR")))
    # por bloque de vendedor
    bl = pd.DataFrame({"compras": c.groupby("contraparte").monto.sum(), "ventas": -ve.groupby("empresa").monto.sum()}).fillna(0)
    bl["dif"] = (bl.compras - bl.ventas).round(2)
    for emp, r in bl.iterrows():
        est = "OK" if abs(r.dif) <= TOL_ELIM else ("INFO" if provisional else "ALERTA")
        v.append(dict(grupo="Libro", check=f"Bloque vendedor {emp}", detalle=f"compras {r.compras:,.2f} vs ventas {r.ventas:,.2f}", valor=r.dif, estado=est))
    # cuentas reclasificadas deben estar amarradas
    mal = c[c.cuenta_rec.map(amarre).isna() & (c.monto.abs() > 0.005)]
    v.append(dict(grupo="Libro", check="Cuentas reclasificadas amarradas", detalle=", ".join(sorted(set(mal.cuenta_rec))) or "todas", valor=len(mal), estado="OK" if mal.empty else "ERROR"))
    # ventas <= saldo de la cuenta en la DATA (solo cuentas de resultado)
    if not provisional:
        d = df[(df.YEAR == str(anio)) & (df.MES == f"{int(mes):02d}")]
        exc = []
        for (emp, cta), m in ve.groupby(["empresa", "cuenta"]).monto.sum().items():
            saldo = d[(d.E == emp) & (d.CUENTA == cta)]["ACUM SOLES"].sum()
            if abs(m) > abs(saldo) + TOL_ELIM:
                exc.append(f"{emp} {cta}: libro {m:,.2f} > DATA {saldo:,.2f}")
        v.append(dict(grupo="Libro", check="Ventas eliminadas <= saldo en la DATA", detalle="; ".join(exc) or "todas dentro del saldo", valor=len(exc), estado="OK" if not exc else "ALERTA"))
    # reglas de materialidad (24, 25, 33)
    for r in ELIM_REGLAS:
        x = c[c.cuenta.str.startswith(r["prefijo"])]
        tot = float(x.monto.sum())
        if abs(tot) > 0.005:
            est = "ALERTA" if abs(tot) > r["umbral"] else "INFO"
            v.append(dict(grupo="Libro", check=f"Regla cuenta {r['prefijo']} ({r['tratamiento']})",
                          detalle=f"{tot:,.2f} eliminados contra gasto/costo; umbral {r['umbral']:,.0f}. {r['nota']}", valor=tot, estado=est))
    if provisional:
        v.append(dict(grupo="Libro", check="Periodo comparativo provisional", detalle="El libro del periodo anterior trae ajustes forzados; se aplica tal cual hasta el cierre.", valor=None, estado="INFO"))
    return v


def eliminacion_balance(df, anio, mes):
    """Eliminacion de CxC/CxP entre relacionadas: por el menor de ambos saldos.
    Devuelve (monto_a_eliminar, detalle dict con diferencias en soles y dolares)."""
    d = df[(df.YEAR == str(anio)) & (df.MES == f"{int(mes):02d}")]
    cxc = float(d[d.CUENTA.isin(CTAS_CXC_VINC)]["ACUM SOLES"].sum())
    cxp = -float(d[d.CUENTA.isin(CTAS_CXP_VINC)]["ACUM SOLES"].sum())
    cxc_me = float(d[d.CUENTA == CTAS_CXC_VINC[1]]["ACUM DOLARES"].sum())
    cxp_me = -float(d[d.CUENTA == CTAS_CXP_VINC[1]]["ACUM DOLARES"].sum())
    cxc_mn, cxp_mn = cxc - float(d[d.CUENTA == CTAS_CXC_VINC[1]]["ACUM SOLES"].sum()), cxp + float(d[d.CUENTA == CTAS_CXP_VINC[1]]["ACUM SOLES"].sum())
    div = float(d[d.CUENTA.isin(CTAS_DIVIDENDOS)]["ACUM SOLES"].sum())
    ant = d[d.CUENTA.isin(CTAS_ANTICIPOS_RELAC)].groupby("E")["ACUM SOLES"].sum().round(2).to_dict()
    det = dict(cxc=cxc, cxp=cxp, dif=cxc - cxp, dif_mn=cxc_mn - cxp_mn, dif_me_soles=(cxc - cxc_mn) - (cxp - cxp_mn),
               cxc_me_usd=cxc_me, cxp_me_usd=cxp_me, dividendos=div, anticipos=ant)
    return min(cxc, cxp), det


def validar_balance(det, provisional=False):
    aj = C.AJUSTE_COMBINACION["etiqueta"]
    v = [dict(grupo="Relacionadas", check="CxC y CxP vinculadas: se netean los saldos cruzados",
              detalle=f"por cobrar {det['cxc']:,.2f} / por pagar {det['cxp']:,.2f}", valor=round(det["dif"], 2), estado="OK" if abs(det["dif"]) <= C.TOL_ELIM else "INFO"),
         dict(grupo="Relacionadas", check=f"Residuo M.N. -> {aj}", detalle="Diferencia por tiempos de registro", valor=round(det["dif_mn"], 2),
              estado="OK" if abs(det["dif_mn"]) <= C.TOL_ELIM else "INFO"),
         dict(grupo="Relacionadas", check=f"Residuo M.E. -> {aj}",
              detalle=f"USD por cobrar {det['cxc_me_usd']:,.2f} / USD por pagar {det['cxp_me_usd']:,.2f} (dif USD {det['cxc_me_usd'] - det['cxp_me_usd']:,.2f}); diferencia de cambio mensual",
              valor=round(det["dif_me_soles"], 2), estado="OK" if abs(det["dif_me_soles"]) <= C.TOL_ELIM else "INFO")]
    if abs(det["dividendos"]) > 0.5:
        v.append(dict(grupo="Relacionadas", check="Dividendos por cobrar (accionistas fuera del grupo)", detalle=C.NOTA_DIVIDENDOS, valor=round(det["dividendos"], 2), estado="INFO"))
    if det["anticipos"]:
        net = round(sum(det["anticipos"].values()), 2)
        v.append(dict(grupo="Relacionadas", check="Anticipos entre relacionadas (132111) netean a cero", detalle=str(det["anticipos"]), valor=net,
                      estado="OK" if abs(net) <= C.TOL_ELIM else "ALERTA"))
    return v
