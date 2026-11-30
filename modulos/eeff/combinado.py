"""Motor del combinado: suma de las empresas + eliminaciones, sobre un Maestro unico."""
from dataclasses import dataclass, field
import pandas as pd

from . import config as C
from . import presentacion as P
from .empresa import Contexto, estado_empresa
from .situacion import aplicar_saldo_inverso
from .redondeo import redondear_gp, redondear_bg, rnd
from .individual import totales_gp
from .eliminaciones import (libro_periodo, efecto_resultados, validar_libro, eliminacion_balance, validar_balance)

from .empresa import K_RES_EJERCICIO  # noqa: E402


def suma_g1(serie, g1):
    """Suma de una Series con clave (g1, g2, g3) para un Grupo 1 dado."""
    return float(sum(v for k, v in serie.items() if k[0] == g1))


@dataclass
class PeriodoCombinado:
    anio: int
    mes: int
    provisional: bool
    gp: pd.DataFrame            # index clave; columnas: empresas, SUMA, ELIM, COMB
    ir: pd.Series               # IR por empresa (positivo = gasto)
    ir_origen: dict
    uai: pd.Series
    bg: pd.Series               # combinado, presentacion final
    bg_por_empresa: dict
    elim_bg: float
    validaciones: list = field(default_factory=list)
    gp_r: pd.DataFrame = None   # G.P. en soles enteros: columnas empresas, SUMA, ELIM, COMB
    ir_r: pd.Series = None      # IR entero por empresa (gasto positivo)
    bg_r: dict = None           # B.G. combinado en soles enteros
    un_r: int = 0               # utilidad neta combinada entera (= suma de lineas redondeadas)
    ajuste_r: int = 0           # ajuste de redondeo absorbido en Resultados Acumulados


@dataclass
class Combinado:
    actual: PeriodoCombinado
    anterior: PeriodoCombinado
    etiquetas_gp: dict
    etiquetas_bg: dict
    maestro_bg: dict
    libro: pd.DataFrame
    reglas: list = field(default_factory=list)

    @property
    def validaciones(self):
        return self.actual.validaciones + [dict(v, check=v["check"] + " [A\u00f1o anterior]") for v in self.anterior.validaciones]


def _periodo(df, ctx, libro, anio, mes, empresas, provisional):
    val = []
    est = {}
    for e in empresas:
        x = estado_empresa(df, ctx, e, anio, mes)
        if x is None:
            val.append(dict(grupo="DATA", check=f"DATA de {e} en {anio}-{int(mes):02d}", detalle="Sin filas", valor=0, estado="ERROR"))
            continue
        est[e] = x
        val += [v for v in x.validaciones if v["grupo"] != "Presentaci\u00f3n"]   # las presentaciones individuales no aplican al combinado
    emp_ok = list(est)
    cols = {e: est[e].gp for e in emp_ok}
    gp = pd.DataFrame(cols).fillna(0.0)
    gp["SUMA"] = gp[emp_ok].sum(axis=1)
    lp = libro_periodo(libro, anio, mes)
    efecto, sin_amarre = efecto_resultados(lp, ctx.am_res)
    gp["ELIM"] = efecto.reindex(gp.index).fillna(0.0)
    extra = efecto.index.difference(gp.index)
    if len(extra):
        add = pd.DataFrame(0.0, index=extra, columns=gp.columns)
        add["ELIM"] = efecto[extra]
        gp = pd.concat([gp, add])
    gp["COMB"] = gp["SUMA"] + gp["ELIM"]
    gp = gp.sort_index()
    val += validar_libro(lp, df, anio, mes, ctx.am_res, provisional)
    for cta, m in sin_amarre:
        val.append(dict(grupo="Libro", check=f"Cuenta {cta} del libro sin amarre en resultados", detalle="", valor=m, estado="ERROR"))
    # --- balance combinado: suma de saldos CRUDOS (sin presentaciones individuales)
    total = pd.concat([est[e].bg_crudo for e in emp_ok], axis=1).fillna(0.0).sum(axis=1)
    res_comb = float(total.get(K_RES_EJERCICIO, 0.0))
    total = total.drop(K_RES_EJERCICIO, errors="ignore")
    total = aplicar_saldo_inverso(total, ctx.mae)          # compensacion de tributos a nivel combinado
    total[K_RES_EJERCICIO] = res_comb
    _, det = eliminacion_balance(df, anio, mes)
    k_cxc, k_cxp = ctx.am_bg[C.CTAS_CXC_VINC[0]], ctx.am_bg[C.CTAS_CXP_VINC[0]]
    total[k_cxc] = total.get(k_cxc, 0.0) - det["cxc"]          # se netean los saldos cruzados
    total[k_cxp] = total.get(k_cxp, 0.0) - det["cxp"]
    aj = C.AJUSTE_COMBINACION
    for mon, dif in (("MN", det["dif_mn"]), ("ME", det["dif_me_soles"])):    # residuo -> Ajuste por combinacion
        if abs(dif) > 0.005:
            lado = "activo" if dif > 0 else "pasivo"
            total[aj[lado][mon]] = total.get(aj[lado][mon], 0.0) + abs(dif)
    val += validar_balance(det, provisional)
    for r in P.vigentes(ctx.reglas, "COMBINADO", anio, mes):           # presentacion del combinado
        if r["tipo"] != "REUBICAR_GRUPO":
            continue
        o, d = P.clave(r["origen"]), P.clave(r["destino"])
        m = float(total.get(o, 0.0))
        total[o] = total.get(o, 0.0) - m
        total[d] = total.get(d, 0.0) + m
        val.append(dict(grupo="Presentaci\u00f3n", check=f"{r['etiqueta']} reubicado en el combinado", detalle=r["nota"], valor=round(m, 2), estado="INFO"))
    act = suma_g1(total, "100"); pas = suma_g1(total, "200"); pat = suma_g1(total, "300")
    ident = round(act - pas - pat, 2)
    val.append(dict(grupo="Combinado", check="Balance combinado: activo = pasivo + patrimonio", detalle=f"activo {act:,.2f}", valor=ident,
                    estado="OK" if abs(ident) <= C.TOL_REPORTE else "ERROR"))
    irs = pd.Series({e: est[e].ir for e in emp_ok})
    val.append(dict(grupo="Combinado", check="IR combinado = suma de los IR individuales", detalle=f"{irs.sum():,.2f}", valor=0.0, estado="INFO"))
    # --- version en soles enteros: cada columna se redondea por separado y el combinado suma enteros
    cols_r = {e: redondear_gp(est[e].gp, est[e].ir) for e in emp_ok}
    elim_r, _ = redondear_gp(efecto, 0.0)
    idx = sorted(set(gp.index) | set(elim_r))
    gp_r = pd.DataFrame({e: pd.Series(cols_r[e][0]).reindex(idx).fillna(0).astype(int) for e in emp_ok})
    gp_r["SUMA"] = gp_r[emp_ok].sum(axis=1)
    gp_r["ELIM"] = pd.Series(elim_r).reindex(idx).fillna(0).astype(int)
    gp_r["COMB"] = gp_r["SUMA"] + gp_r["ELIM"]
    ir_r = pd.Series({e: cols_r[e][1] for e in emp_ok}, dtype=int)
    un_r = totales_gp(dict(gp_r["COMB"].items()), int(ir_r.sum()))["un"]
    bg_r, aj = redondear_bg(total, un_r)
    val.append(dict(grupo="Redondeo", check="Combinado: balance cuadra exacto tras redondear",
                    detalle=f"Ajuste absorbido en Resultados Acumulados: {aj:+d}", valor=aj, estado="OK" if abs(aj) <= 10 else "ALERTA"))
    return PeriodoCombinado(anio, int(mes), provisional, gp, irs, {e: est[e].ir_origen for e in emp_ok},
                            pd.Series({e: est[e].uai for e in emp_ok}), total.sort_index(), {e: est[e].bg_crudo for e in emp_ok}, det["cxc"] + det["cxp"], val,
                            gp_r, ir_r, bg_r, int(un_r), int(aj))


def combinar(df, maestros, libro, anio, mes, empresas=None):
    empresas = empresas or C.ORDEN
    ctx = Contexto.crear(maestros)
    actual = _periodo(df, ctx, libro, anio, mes, empresas, provisional=False)
    anterior = _periodo(df, ctx, libro, anio - 1, mes, empresas, provisional=True)
    return Combinado(actual, anterior, ctx.et_gp, ctx.etiquetas_bg(), ctx.mae, libro, ctx.reglas)
