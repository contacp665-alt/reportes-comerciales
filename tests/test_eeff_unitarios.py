"""Pruebas que no necesitan archivos: reglas contables y jerarquia."""
import unittest
import pandas as pd

from modulos.eeff.jerarquia import dividir, construir
from modulos.eeff.resultados import impuesto_renta
from modulos.eeff.situacion import aplicar_saldo_inverso, saldos_balance
from modulos.eeff import presentacion as P


def _dp(cuentas):
    return pd.DataFrame({"CUENTA": list(cuentas), "ACUM SOLES": list(cuentas.values())})


class TestJerarquia(unittest.TestCase):
    def test_dividir(self):
        self.assertEqual(dividir("Cta. Corriente - Banco Continental M.N."), ("Cta. Corriente", "Banco Continental M.N."))
        self.assertEqual(dividir("Cta. Corriente - Banco Continental M.N. (Detracci\u00f3n)")[0], "Cta. Corriente")
        self.assertEqual(dividir("Caja"), (None, "Caja"))
        self.assertEqual(dividir("Impuesto a la Renta Diferido-"), (None, "Impuesto a la Renta Diferido"))

    def test_agrupa_por_rubro_no_por_contiguidad(self):
        f = construir([(1, "Remun - A", 1.0), (2, "Otro", 5.0), (3, "Remun - B", 2.0)])
        self.assertEqual([x["tipo"] for x in f], ["rubro", "detalle", "detalle", "linea"])
        self.assertAlmostEqual(f[0]["valor"], 3.0)

    def test_rubro_con_un_detalle_va_en_una_linea(self):
        f = construir([(1, "Rubro - Unico", 4.0)])
        self.assertEqual(len(f), 1)
        self.assertEqual(f[0]["texto"], "Rubro - Unico")

    def test_nombres_repetidos_se_suman(self):
        f = construir([(1, "Fondo Fijo", 10.0), (2, "Fondo Fijo", 5.0)])
        self.assertEqual(len(f), 1)
        self.assertAlmostEqual(f[0]["valor"], 15.0)


class TestImpuestoRenta(unittest.TestCase):
    def test_enero_noviembre_en_memoria(self):
        ir, origen, mem = impuesto_renta(_dp({"791111": 0.0}), 1000.0, 9)
        self.assertAlmostEqual(ir, 295.0)
        self.assertTrue(mem)

    def test_perdida_no_genera_ir(self):
        ir, _, _ = impuesto_renta(_dp({"791111": 0.0}), -500.0, 9)
        self.assertEqual(ir, 0.0)

    def test_respeta_asientos_88(self):
        ir, origen, mem = impuesto_renta(_dp({"881111": 300.0, "882111": 50.0}), 1000.0, 9)
        self.assertAlmostEqual(ir, 350.0)
        self.assertFalse(mem)

    def test_diciembre_usa_cuentas_88(self):
        ir, _, mem = impuesto_renta(_dp({"881111": 700.0, "882111": -20.0}), 9999.0, 12)
        self.assertAlmostEqual(ir, 680.0)
        self.assertFalse(mem)


class TestSaldoInverso(unittest.TestCase):
    def test_pasivo_con_saldo_deudor_pasa_a_activo(self):
        mae = {("200", "030", "004"): {"Saldo Inverso": "Y", "Grupo 1.1": "100", "Grupo 2.1": "030", "Grupo 3.1": "010"},
               ("200", "030", "005"): {"Saldo Inverso": "N", "Grupo 1.1": None, "Grupo 2.1": None, "Grupo 3.1": None}}
        r = aplicar_saldo_inverso({("200", "030", "004"): -100.0, ("200", "030", "005"): -7.0}, mae)
        self.assertAlmostEqual(r[("100", "030", "010")], 100.0)
        self.assertAlmostEqual(r[("200", "030", "005")], -7.0)     # 'N' no se invierte

    def test_acepta_variantes(self):
        for marca in ("SI", "y", "S", "YES", "1"):
            mae = {("200", "030", "004"): {"Saldo Inverso": marca, "Grupo 1.1": "100", "Grupo 2.1": "030", "Grupo 3.1": "010"}}
            r = aplicar_saldo_inverso({("200", "030", "004"): -5.0}, mae)
            self.assertIn(("100", "030", "010"), r.index)


def _df(d):
    return pd.DataFrame({"CUENTA": list(d), "ACUM SOLES": list(d.values())})


AMARRE = pd.Series({"132111": ("200", "020", "003"), "431211": ("200", "020", "003"),
                    "401861": ("100", "030", "013"), "401711": ("200", "030", "004"),
                    "422111": ("100", "040", "008")})
DP = _df({"132111": 500000.0, "431211": -208420.0, "401861": 246287.0, "401711": -485000.0, "422111": 567.0})


class TestPresentacion(unittest.TestCase):
    def test_sin_reglas_el_anticipo_netea_cxp_vinculadas(self):
        s, sin, ap = saldos_balance(DP, AMARRE, 0.0, [])
        self.assertAlmostEqual(s[("200", "020", "003")], -291580.0)
        self.assertEqual(ap, [])

    def test_reglas_de_ts(self):
        reglas = P.vigentes(P.cargar({}), "TS", 2026, 9)
        s, _, ap = saldos_balance(DP, AMARRE, 0.0, reglas)
        self.assertAlmostEqual(s[("100", "030", "900")], 500000.0)            # anticipo como otras CxC
        self.assertAlmostEqual(s[("200", "020", "003")], 208420.0)            # CxP vinculadas sin el anticipo
        self.assertAlmostEqual(s[("100", "030", "013")], 0.0)                 # ITAN compensado
        self.assertAlmostEqual(s[("200", "030", "004")], 485000.0 - 246287.0)  # contra el IR por pagar
        self.assertEqual({a[0] for a in ap}, {"Anticipos a relacionadas", "ITAN contra IR por pagar"})

    def test_la_compensacion_no_cambia_el_total(self):
        reglas = P.vigentes(P.cargar({}), "TS", 2026, 9)
        a, _, _ = saldos_balance(DP, AMARRE, 0.0, [])
        b, _, _ = saldos_balance(DP, AMARRE, 0.0, reglas)
        act = lambda x: sum(v for k, v in x.items() if k[0] == "100")
        pas = lambda x: sum(v for k, v in x.items() if k[0] == "200")
        self.assertAlmostEqual(act(a) - pas(a), act(b) - pas(b))

    def test_otra_empresa_no_recibe_reglas_de_ts(self):
        s, _, ap = saldos_balance(DP, AMARRE, 0.0, P.vigentes(P.cargar({}), "IS", 2026, 9))
        self.assertEqual(ap, [])

    def test_regla_de_tts_mueve_anticipos_a_proveedores(self):
        s, _, ap = saldos_balance(DP, AMARRE, 0.0, P.vigentes(P.cargar({}), "TTS", 2026, 9))
        self.assertAlmostEqual(s[("100", "050", "900")], 567.0)
        self.assertNotIn(("100", "040", "008"), s.index)

    def test_vigencia_por_periodo(self):
        regla = {"empresa": "TS", "tipo": "REUBICAR_CUENTA", "origen": "132111", "desde": "2026-10", "activo": "SI",
                 "destino": "100-030-900", "etiqueta": "x", "contra": "", "condicion": "", "hasta": "", "nota": ""}
        reglas = P.cargar({"Presentacion": pd.DataFrame([regla])})
        self.assertEqual(P.vigentes(reglas, "TS", 2026, 9), [])
        self.assertEqual(len(P.vigentes(reglas, "TS", 2026, 10)), 1)

    def test_hoja_presentacion_reemplaza_defaults_y_respeta_activo_no(self):
        filas = [{"empresa": "TS", "tipo": "COMPENSAR", "origen": "401861", "contra": "401711", "activo": "NO"},
                 {"empresa": "CP", "tipo": "REUBICAR_GRUPO", "origen": "100-040-008", "destino": "100-050-900", "activo": "SI", "etiqueta": "A"}]
        reglas = P.cargar({"Presentacion": pd.DataFrame(filas)})
        self.assertEqual([r["empresa"] for r in reglas], ["CP"])

    def test_tipo_desconocido_falla(self):
        with self.assertRaises(ValueError):
            P.cargar({"Presentacion": pd.DataFrame([{"empresa": "TS", "tipo": "INVENTADO"}])})

    def test_grupo_mal_escrito_falla(self):
        with self.assertRaises(ValueError):
            P.clave("100-030")


if __name__ == "__main__":
    unittest.main()
