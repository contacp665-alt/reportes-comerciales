"""Estado individual de una empresa: G.P. por funcion, IR y B.G. (con reglas de presentacion)."""
from dataclasses import dataclass, field
import pandas as pd

from . import config as C
from . import presentacion as P
from .resultados import amarre_resultados, lineas_resultado, utilidad_antes_ir, impuesto_renta, periodo
from .situacion import amarre_situacion, maestro_situacion, saldos_balance, resultado_pyg, aplicar_saldo_inverso

K_RES_EJERCICIO = ("300", "010", "900")


@dataclass
class Contexto:
    maestros: dict
    am_res: pd.Series
    et_gp: dict
    am_bg: pd.Series
    mae: dict
    reglas: list

    @classmethod
    def crear(cls, maestros):
        am_res, et_gp = amarre_resultados(maestros)
        return cls(maestros, am_res, et_gp, amarre_situacion(maestros), maestro_situacion(maestros), P.cargar(maestros))

    def etiquetas_bg(self):
        et = {k: r["Descripci\u00f3n Local"] for k, r in self.mae.items()}
        et[K_RES_EJERCICIO] = "Resultado del periodo (acumulado)"
        et.update(P.etiquetas_virtuales(self.reglas))
        for mon, txt in (("MN", "M.N."), ("ME", "M.E.")):
            for lado in ("activo", "pasivo"):
                et[C.AJUSTE_COMBINACION[lado][mon]] = f"{C.AJUSTE_COMBINACION['etiqueta']} - {txt}"
        return et


@dataclass
class EstadoEmpresa:
    emp: str
    anio: int
    mes: int
    gp: pd.Series              # acumulado: clave -> valor (ingresos +, costos y gastos -)
    gp_mes: pd.Series          # movimiento del mes (MES SOLES), mismo signo
    uai: float
    ir: float                  # positivo = gasto
    ir_origen: str
    resultado: float           # resultado neto (UAI - IR)
    bg_crudo: pd.Series        # sin reglas ni saldo inverso (insumo del combinado)
    bg: pd.Series              # presentado: reglas + saldo inverso
    validaciones: list = field(default_factory=list)
    aplicadas: list = field(default_factory=list)


def estado_empresa(df, ctx, emp, anio, mes):
    dp = periodo(df, emp, anio, mes)
    if dp.empty:
        return None
    val = []
    lin = lineas_resultado(dp, ctx.am_res)
    lin_mes = lineas_resultado(dp, ctx.am_res, "MES SOLES")
    uai = utilidad_antes_ir(lin)
    ir, origen, en_memoria = impuesto_renta(dp, uai, mes)
    ir_mem = ir if en_memoria else 0.0
    res = resultado_pyg(dp, ir_mem)
    crudo, sin, _ = saldos_balance(dp, ctx.am_bg, ir_mem, [])
    reglas = P.vigentes(ctx.reglas, emp, anio, mes)
    pres, _, aplicadas = saldos_balance(dp, ctx.am_bg, ir_mem, reglas)
    act = sum(v for k, v in crudo.items() if k[0] == "100")
    pas = sum(v for k, v in crudo.items() if k[0] == "200")
    pat = sum(v for k, v in crudo.items() if k[0] == "300")
    ident = round(act - pas - pat - res, 2)
    val.append(dict(grupo="Empresas", check=f"{emp}: activo = pasivo + patrimonio + resultado", detalle=f"activo {act:,.2f}",
                    valor=ident, estado="OK" if abs(ident) <= C.TOL_REPORTE else "ERROR"))
    if len(sin):
        val.append(dict(grupo="Empresas", check=f"{emp}: cuentas de balance sin amarre", detalle=", ".join(sin.index),
                        valor=round(sin.sum(), 2), estado="ERROR"))
    real_ir = 0.0 if en_memoria else ir
    dif_fun = round(uai - (ir_mem if en_memoria else real_ir) - res, 2)
    val.append(dict(grupo="Empresas", check=f"{emp}: resultado por funcion = resultado de la DATA", detalle=f"UAI {uai:,.2f}; IR {ir:,.2f} ({origen})",
                    valor=dif_fun, estado="OK" if abs(dif_fun) <= C.TOL_REPORTE else "ALERTA"))
    for et, cta, m in aplicadas:
        val.append(dict(grupo="Presentaci\u00f3n", check=f"{emp}: {et}", detalle=f"cuenta(s) {cta}", valor=round(m, 2), estado="INFO"))
    inv = aplicar_saldo_inverso(pres, ctx.mae)
    crudo = crudo.copy()
    crudo[K_RES_EJERCICIO] = res
    inv[K_RES_EJERCICIO] = res
    return EstadoEmpresa(emp, int(anio), int(mes), lin, lin_mes, uai, ir, origen, uai - ir, crudo.sort_index(), inv.sort_index(), val, aplicadas)
