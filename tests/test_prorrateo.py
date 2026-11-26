import unittest
import pandas as pd
from modulos.prorrateo import prorratear_ventas_mensuales


class ProrrateoTests(unittest.TestCase):
    def setUp(self):
        self.kardex = pd.DataFrame([
            {"Periodo_Mes": "202601", "Doc_Cruce": "F001", "Item": "A", "Cant_Kardex": -4, "Costo": 200.0},
            {"Periodo_Mes": "202602", "Doc_Cruce": "F001", "Item": "A", "Cant_Kardex": -6, "Costo": 300.0},
        ])
        self.ventas = pd.DataFrame([
            {"Doc_Cruce": "F001", "Item": "A", "Cant_Ventas": 20, "Ventas_Facturadas": 2000.0},
        ])

    def test_prorrateo_parcial_conserva_venta_reconocida(self):
        resultado = prorratear_ventas_mensuales(self.kardex, self.ventas)
        self.assertAlmostEqual(resultado["Ventas"].sum(), 1000.0)
        self.assertAlmostEqual(resultado.loc[0, "Ventas"], 400.0)
        self.assertAlmostEqual(resultado.loc[1, "Ventas"], 600.0)

    def test_despacho_completo_reconoce_factura_completa(self):
        ventas = self.ventas.copy()
        ventas["Cant_Ventas"] = 10
        resultado = prorratear_ventas_mensuales(self.kardex, ventas)
        self.assertAlmostEqual(resultado["Ventas"].sum(), 2000.0)


    def test_cero_despacho_no_reconoce_venta(self):
        kardex = pd.DataFrame([
            {"Periodo_Mes": "202601", "Doc_Cruce": "F002", "Item": "B", "Cant_Kardex": 0, "Costo": 0.0},
        ])
        ventas = pd.DataFrame([
            {"Doc_Cruce": "F002", "Item": "B", "Cant_Ventas": 5, "Ventas_Facturadas": 500.0},
        ])
        resultado = prorratear_ventas_mensuales(kardex, ventas)
        self.assertAlmostEqual(resultado["Ventas"].sum(), 0.0)

    def test_total_mensual_no_supera_facturacion(self):
        resultado = prorratear_ventas_mensuales(self.kardex, self.ventas)
        self.assertLessEqual(resultado["Ventas"].sum(), self.ventas["Ventas_Facturadas"].sum())


if __name__ == "__main__":
    unittest.main()
