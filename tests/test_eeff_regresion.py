"""Regresion contra tus archivos reales (carpeta data/, ignorada por git; no hay cifras en el repo).
Se omiten solas si faltan los archivos. Periodo de control: setiembre 2026."""
import unittest
import openpyxl
import eeff_helpers as H
from modulos.eeff import config as C
from modulos.eeff.cargas import leer_data, leer_maestros, leer_libro
from modulos.eeff.combinado import combinar, suma_g1
from modulos.eeff.resultados import seccion
from modulos.eeff.jerarquia import dividir
from modulos.eeff.empresa import Contexto, estado_empresa, K_RES_EJERCICIO
from modulos.eeff import bancos

F_DATA = H.buscar("Data general.xlsx", "Data_general.xlsx")
F_MAE = H.buscar("Maestros.xlsx")
F_LIB = H.buscar("Eliminaciones.xlsx", "Data_para_consolidacion_eliminaciones.xlsx")
F_CONS = H.buscar("Consolidado*.xlsx")
ANIO, MES = 2026, 9
TOL = C.TOL_REPORTE
_cache = {}


def _res():
    if "r" not in _cache:
        df, mae, lib = leer_data(F_DATA), leer_maestros(F_MAE), leer_libro(F_LIB)
        _cache.update(df=df, mae=mae, lib=lib, r=combinar(df, mae, lib, ANIO, MES))
    return _cache["r"]


@unittest.skipUnless(F_DATA and F_MAE and F_LIB, "faltan DATA, Maestros o Eliminaciones en data/")
class TestCombinado(unittest.TestCase):
    def test_data_completa_en_las_6_empresas(self):
        r = _res()
        for v in r.actual.validaciones:
            if v["grupo"] == "DATA":
                self.fail(v["check"])
        self.assertEqual(len(r.actual.ir), 6)

    def test_sin_errores_en_validaciones(self):
        errores = [v for v in _res().validaciones if v["estado"] == "ERROR"]
        self.assertEqual(errores, [], msg=str(errores))

    def test_identidad_por_empresa(self):
        for v in _res().actual.validaciones:
            if "activo = pasivo + patrimonio + resultado" in v["check"]:
                self.assertLessEqual(abs(v["valor"]), TOL, v["check"])

    def test_libro_cuadra(self):
        lib = _cache["lib"]
        x = lib[(lib.anio == ANIO) & (lib.mes == MES)]
        self.assertAlmostEqual(x[x.lado == "compra"].monto.sum() + x[x.lado == "venta"].monto.sum(), 0.0, delta=C.TOL_ELIM)

    def test_balance_combinado_cuadra(self):
        a = _res().actual.bg
        self.assertAlmostEqual(suma_g1(a, "100") - suma_g1(a, "200") - suma_g1(a, "300"), 0.0, delta=TOL)

    def test_residuo_de_relacionadas_va_a_ajuste_por_combinacion(self):
        a = _res().actual
        self.assertAlmostEqual(a.bg.get(("100", "020", "002"), 0.0), 0.0, delta=0.01)   # CxC vinculadas neteadas
        self.assertAlmostEqual(a.bg.get(("200", "020", "003"), 0.0), 0.0, delta=0.01)   # CxP vinculadas neteadas
        aj = a.bg.get(("100", "020", "901"), 0.0) + a.bg.get(("100", "020", "902"), 0.0)
        self.assertGreater(aj, 0)

    def test_comparativo_solo_mismo_mes_anio_anterior(self):
        r = _res()
        self.assertEqual((r.anterior.anio, r.anterior.mes), (ANIO - 1, MES))

    def test_ir_combinado_es_suma_de_individuales(self):
        """El IR combinado se suma empresa por empresa (29.5% de la UAI de cada una con utilidad), no se recalcula."""
        a = _res().actual
        esperado = sum(C.IR_TASA * max(u, 0.0) for u in a.uai.values)
        self.assertAlmostEqual(a.ir.sum(), esperado, delta=0.01)


@unittest.skipUnless(F_DATA and F_MAE and F_LIB and F_CONS, "falta el Consolidado de referencia en data/")
class TestContraConsolidado(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        _res()
        cls.wb = openpyxl.load_workbook(F_CONS, data_only=True)

    def test_totales_balance(self):
        ws = self.wb["B.G."]
        a = _res().actual.bg
        for etiqueta, g1 in (("total activo", "100"), ("total pasivo", "200")):
            ref = H.valor_fila(ws, etiqueta, 3, exacto=True)
            self.assertIsNotNone(ref, etiqueta)
            self.assertAlmostEqual(suma_g1(a, g1), ref, delta=TOL, msg=etiqueta)

    def test_ventas_y_utilidad_neta(self):
        ws = self.wb["G.P."]
        a = _res().actual
        ventas = sum(v for k, v in a.gp["COMB"].items() if k[0] == "100")
        self.assertAlmostEqual(ventas, H.valor_fila(ws, "ventas netas", 4), delta=TOL)
        uai = sum(v for k, v in a.gp["COMB"].items() if k[0] in ("100", "200", "300", "400"))
        un = uai - a.ir.sum()
        self.assertAlmostEqual(un, H.valor_fila(ws, "utilidad neta", 4), delta=TOL)

    def test_lineas_anexo_gp_suma_bruta(self):
        """Las lineas del Anexo G.P. del Consolidado son la suma BRUTA de las 6 empresas (las eliminaciones van en un bloque)."""
        ws = self.wb["Anexo G.P."]
        a = _res()
        et = {}
        for k, v in a.etiquetas_gp.items():
            et[k] = H.norm(v)
        secmap = {"ventas netas": "VENTAS", "costo de ventas": "COSTO", "gastos administrativos": "ADM", "gastos de venta": "VTA",
                  "otros ingresos": "OTROS_ING", "ingresos financieros": "ING_FIN", "gastos financieros": "GAST_FIN",
                  "diferencia de cambio neto": "DC"}
        motor = {}
        for k, v in a.actual.gp["SUMA"].items():
            motor[(seccion(k), et.get(k, ""))] = motor.get((seccion(k), et.get(k, "")), 0.0) + v
        sec, comparadas = None, 0
        for r in range(4, ws.max_row + 1):
            n = ws.cell(r, 2).value
            if not n:
                continue
            n = H.norm(n)
            if n in secmap:
                sec = secmap[n]
                continue
            if n.startswith(("ventas ", "gastos de la", "alquileres vinc")) and sec in ("VENTAS", "COSTO", "ADM", "VTA", "OTROS_ING") and n.split()[0] in ("ventas", "gastos", "alquileres") and (sec, n) not in motor:
                continue
            v = ws.cell(r, 3).value
            if isinstance(v, (int, float)) and (sec, n) in motor:
                signo = 1.0
                self.assertAlmostEqual(motor[(sec, n)] * signo, float(v) * (1 if sec in ("VENTAS", "OTROS_ING", "ING_FIN", "DC") else -1), delta=TOL, msg=f"{sec} {n}")
                comparadas += 1
        self.assertGreater(comparadas, 40)


REPORTES = {"copellantas": "CP", "industrial": "IS", "reencauchadora": "RS", "th corp": "TH", "tire sol": "TS", "truck": "TTS"}
F_REPS = {sig: f for f in __import__("glob").glob(H.DATA_DIR + "/reportes/*.xlsx")
          for k, sig in REPORTES.items() if k in f.lower().replace("_", " ")}


G2 = {("100", "010"): "efectivo y equivalente de efectivo", ("100", "020"): "cuentas por cobrar comerciales (neto)",
      ("100", "030"): "otras cuentas por cobrar", ("100", "040"): "existencias", ("100", "050"): "gastos pagados por anticipado",
      ("100", "060"): "propiedad, planta y equipo (neto)", ("200", "010"): "sobregiros bancarios",
      ("200", "020"): "cuentas por pagar comerciales", ("200", "030"): "otras cuentas por pagar",
      ("200", "040"): "parte corriente de deuda a largo plazo", ("200", "050"): "deudas a largo plazo",
      ("200", "060"): "impuesto a la renta diferido"}


@unittest.skipUnless(F_DATA and F_MAE and F_LIB and len(F_REPS) == 6, "faltan los 6 reportes individuales (xlsx) en data/reportes/")
class TestBalanceIndividual(unittest.TestCase):
    """B.G. de cada empresa con las reglas de presentacion (TS: anticipo e ITAN; TTS: anticipos a proveedores)."""

    def test_bg_de_cada_empresa(self):
        _res()
        ctx = Contexto.crear(_cache["mae"])
        for sig, f in F_REPS.items():
            ws = openpyxl.load_workbook(f, data_only=True)["B.G."]
            rep = {H.norm(ws.cell(r, 2).value): ws.cell(r, 3).value for r in range(10, 60)
                   if ws.cell(r, 2).value and isinstance(ws.cell(r, 3).value, (int, float))}
            x = estado_empresa(_cache["df"], ctx, sig, ANIO, MES)
            g2 = {}
            for k, v in x.bg.items():
                if k != K_RES_EJERCICIO:
                    g2[(k[0], k[1])] = g2.get((k[0], k[1]), 0.0) + v
            for k, lab in G2.items():
                if lab in rep:
                    self.assertAlmostEqual(g2.get(k, 0.0), rep[lab], delta=TOL, msg=f"{sig} {lab}")
            for lab, g1 in (("total activo", "100"), ("total pasivo", "200")):
                self.assertAlmostEqual(sum(v for k, v in x.bg.items() if k[0] == g1), rep[lab], delta=C.TOL_TOTAL, msg=f"{sig} {lab}")

    def test_sin_las_reglas_ts_no_cuadra(self):
        """Prueba negativa: sin la hoja Presentacion el B.G. de TS difiere en ~253 mil (las reglas son necesarias)."""
        _res()
        ctx = Contexto.crear(_cache["mae"])
        ctx.reglas = []
        ws = openpyxl.load_workbook(F_REPS["TS"], data_only=True)["B.G."]
        rep = H.valor_fila(ws, "total activo", 3, exacto=True)
        x = estado_empresa(_cache["df"], ctx, "TS", ANIO, MES)
        self.assertGreater(abs(sum(v for k, v in x.bg.items() if k[0] == "100") - rep), 100000)


@unittest.skipUnless(F_DATA and F_MAE and F_LIB, "faltan DATA, Maestros o Eliminaciones en data/")
class TestBancos(unittest.TestCase):
    def test_reportes_para_bancos(self):
        import tempfile
        _res()
        with tempfile.TemporaryDirectory() as d:
            arch = bancos.generar_bancos(_cache["df"], _cache["mae"], _cache["lib"], ANIO, MES, d, ["TS", "COMBINADO"], combinado=_res())
            self.assertEqual(len(arch), 4)                         # 2 entidades x 2 modalidades
            for f in arch:
                wb = openpyxl.load_workbook(f)
                self.assertEqual(wb.sheetnames, ["B.G.", "G.P.", "Anexo BG", "Anexo GP"])   # sin naturaleza, sin lineas de negocio, sin USD
                ncols = wb["B.G."].max_column
                self.assertEqual(ncols, 3 if f.endswith("comparativo.xlsx") else 2)

    def test_bg_banco_combinado_coincide_con_el_motor(self):
        """Los totales del reporte para bancos salen de las mismas cifras del combinado (formulas recalculadas aparte)."""
        r = _res()
        e = bancos.estado_banco_combinado(r)
        self.assertAlmostEqual(sum(v for k, v in e.bg_a.items() if k[0] == "100"), suma_g1(r.actual.bg, "100"), delta=6)   # soles enteros
        self.assertAlmostEqual(sum(e.gp_a.values()) - e.ir_a, sum(v for k, v in r.actual.gp["COMB"].items() if k[0] in ("100", "200", "300", "400")) - r.actual.ir.sum(), delta=8)


@unittest.skipUnless(F_DATA and F_MAE and F_LIB and len(F_REPS) == 6, "faltan los 6 reportes individuales (xlsx) en data/reportes/")
class TestReportesIndividuales(unittest.TestCase):
    """G.P. acumulado de cada empresa: ventas (fila 10), costo (11) y utilidad antes de impuestos (20), columna K."""

    def test_gp_de_cada_empresa(self):
        a = _res().actual
        for sig, f in F_REPS.items():
            ws = openpyxl.load_workbook(f, data_only=True)["G.P."]
            ventas = sum(v for k, v in a.gp[sig].items() if k[0] == "100")
            costo = sum(v for k, v in a.gp[sig].items() if k[0] == "200")
            self.assertAlmostEqual(ventas, ws.cell(10, 11).value, delta=TOL, msg=f"{sig} ventas")
            self.assertAlmostEqual(costo, ws.cell(11, 11).value, delta=TOL, msg=f"{sig} costo")
            self.assertAlmostEqual(a.uai[sig], ws.cell(20, 11).value, delta=TOL, msg=f"{sig} UAI")


@unittest.skipUnless(F_MAE, "falta Maestros.xlsx en data/")
class TestMaestroJerarquia(unittest.TestCase):
    def test_separador_en_conceptos_nivel_3(self):
        m = leer_maestros(F_MAE)["Maestro_Estado_Situacion"]
        n3 = m[m.Nivel == "3"]
        con = n3[n3["Descripci\u00f3n Local"].fillna("").str.contains(" - ")]
        self.assertGreater(len(con), 40)
        for t in con["Descripci\u00f3n Local"]:
            self.assertEqual(t.count(" - "), 1, t)           # un solo separador
        rubros = {}
        for (g2, t) in zip(con["Grupo 2"], con["Descripci\u00f3n Local"]):
            rubros.setdefault(dividir(t)[0], set()).add((g2))
        self.assertTrue(all(len(v) == 1 for v in rubros.values()))   # cada rubro cae en un solo Grupo 2


if __name__ == "__main__":
    unittest.main()
