"""Redondeo a soles enteros y lineas de negocio (sin archivos externos)."""
import io
import unittest
import openpyxl
from modulos.eeff.redondeo import rnd, mayor_resto, redondear_gp, redondear_bg, suma_g1, K_RES_EJERCICIO
from modulos.eeff.lineas_negocio import leer_lineas, distribuir, LineasEmpresa


class TestRnd(unittest.TestCase):
    def test_mitad_lejos_de_cero_como_excel(self):
        self.assertEqual([rnd(2.5), rnd(-2.5), rnd(0.4999), rnd(-0.5), rnd(1363838.49)], [3, -3, 0, -1, 1363838])


class TestMayorResto(unittest.TestCase):
    def test_suma_exacta_y_lineas_cercanas(self):
        v = [281635.44, 32712.39, 100.0]
        r = mayor_resto(rnd(sum(v)), v)
        self.assertEqual(sum(r), rnd(sum(v)))
        for a, b in zip(r, v):
            self.assertLessEqual(abs(a - b), 1)

    def test_el_ajuste_va_a_la_mayor_parte_decimal(self):
        # total 10: pisos 3+3+3 = 9 -> el +1 va a la linea con mayor decimal (.9)
        self.assertEqual(mayor_resto(10, [3.2, 3.9, 3.0]), [3, 4, 3])

    def test_con_negativos(self):
        v = [-186.6, -0.9, 50.2]
        self.assertEqual(sum(mayor_resto(rnd(sum(v)), v)), rnd(sum(v)))


class TestRedondeoGP(unittest.TestCase):
    def test_total_de_seccion_se_redondea_como_total(self):
        # dos lineas de gasto adm: -10.4 y -10.4 -> total -20.8 -> -21 (no -20 como sumando lineas redondeadas)
        lin = {("300", "010", "001"): -10.4, ("300", "010", "002"): -10.4}
        r, ir = redondear_gp(lin, 5.5)
        self.assertEqual(sum(r.values()), -21)
        self.assertEqual(ir, 6)

    def test_secciones_independientes(self):
        lin = {("100", "010", "001"): 100.4, ("200", "010", "001"): -60.4}
        r, _ = redondear_gp(lin, 0)
        self.assertEqual((r[("100", "010", "001")], r[("200", "010", "001")]), (100, -60))


class TestRedondeoBG(unittest.TestCase):
    BG = {("100", "010", "001"): 100.6, ("100", "010", "002"): 50.6, ("200", "020", "001"): 60.4,
          ("300", "010", "001"): 70.0, ("300", "010", "004"): 10.2, ("300", "010", "005"): 5.1, K_RES_EJERCICIO: 6.4}

    def test_balance_cuadra_exacto(self):
        r, aj = redondear_bg(self.BG, 6)
        self.assertEqual(suma_g1(r, "100"), suma_g1(r, "200") + suma_g1(r, "300"))

    def test_resultado_del_ejercicio_es_la_utilidad_neta_del_gp(self):
        r, _ = redondear_bg(self.BG, 6)
        self.assertEqual(r[K_RES_EJERCICIO], 6)

    def test_el_ajuste_queda_en_resultados_acumulados_y_no_en_capital(self):
        r, aj = redondear_bg(self.BG, 6)
        self.assertEqual(r[("300", "010", "001")], 70)
        self.assertEqual(r[("300", "010", "004")] + r[("300", "010", "005")], suma_g1(r, "100") - suma_g1(r, "200") - 70 - 6)

    def test_activo_se_redondea_por_rubro(self):
        r, _ = redondear_bg(self.BG, 6)
        self.assertEqual(r[("100", "010", "001")] + r[("100", "010", "002")], rnd(151.2))


def _libro_lineas():
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "IS"
    ws.append(["", "BANDAS", "OTROS", "TOTAL"])
    ws.append(["Ventas Netas", 700.4, 300.4, "=B2+C2"])
    ws.append(["Costo de Ventas", -500.0, -200.0, "=B3+C3"])
    b = io.BytesIO()
    wb.save(b)
    return b.getvalue()


class TestLineasNegocio(unittest.TestCase):
    def test_lee_hoja_por_empresa_ignora_total(self):
        d = leer_lineas(_libro_lineas())
        self.assertEqual(d["IS"].nombres, ["BANDAS", "OTROS"])
        self.assertEqual((d["IS"].ventas, d["IS"].costo), ([700, 300], [-500, -200]))

    def test_distribucion_suma_exacta_y_valida_contra_el_gp(self):
        le = LineasEmpresa("IS", ["A", "B"], [700, 300], [-500, -200])
        gp = dict(ventas=1000, costo=-700, adm=-101, vta=-50, otros=3, ifin=1, gfin=-2, dc=7, ir=-30)
        mat, val = distribuir(le, gp)
        for conc, clave in (("Gastos de Administración", "adm"), ("Gastos de Ventas", "vta"), ("Otros Ingresos", "otros"), ("Impuesto a la Renta", "ir")):
            self.assertEqual(sum(mat[conc]), gp[clave])
        self.assertTrue(all(v["estado"] == "OK" for v in val))

    def test_archivo_de_otro_periodo_da_error_y_alerta(self):
        le = LineasEmpresa("IS", ["A"], [900], [-700])
        gp = dict(ventas=1000, costo=-700, adm=0, vta=0, otros=0, ifin=0, gfin=0, dc=0, ir=0)
        _, val = distribuir(le, gp)
        estados = [v["estado"] for v in val]
        self.assertIn("ERROR", estados)
        self.assertIn("ALERTA", estados)


if __name__ == "__main__":
    unittest.main()
