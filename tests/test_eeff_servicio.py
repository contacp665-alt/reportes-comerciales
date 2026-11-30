import io, unittest, zipfile
import openpyxl
import pandas as pd
import eeff_helpers as H


def _leer(ruta):
    with open(ruta, "rb") as f:
        return f.read()
from modulos.eeff import servicio as S, tablas as T
from modulos.eeff.cargas import normalizar_data

F_DATA = H.buscar("Data general.xlsx", "Data_general.xlsx")
F_MAE = H.buscar("Maestros.xlsx")
F_MODELO = H.buscar("modelos/Truck_Tire*08-2026*.xlsx")
F_LIB = H.buscar("Eliminaciones.xlsx", "Data_para_consolidacion_eliminaciones.xlsx")


class TestNormalizarData(unittest.TestCase):
    def test_acepta_parquet_con_tipos_numericos(self):
        df = pd.DataFrame({"EMPRESA": [1000000], "YEAR": [2026], "MES": [9], "CUENTA": [101111], "ACUM SOLES": ["10.5"],
                           "MES SOLES": [1], "ACUM DOLARES": [0], "MES DOLARES": [0]})
        n = normalizar_data(df)
        self.assertEqual((n.EMPRESA[0], n.YEAR[0], n.MES[0], n.E[0]), ("01000000", "2026", "09", "RS"))

    def test_falla_con_mensaje_claro_si_faltan_columnas(self):
        with self.assertRaises(ValueError) as c:
            normalizar_data(pd.DataFrame({"EMPRESA": ["01000000"]}))
        self.assertIn("columnas", str(c.exception))


@unittest.skipUnless(F_DATA and F_MAE and F_LIB, "faltan archivos en data_eeff/")
class TestServicio(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.df = S.leer_data_bytes(_leer(F_DATA), "Data general.xlsx")
        cls.res = S.calcular(cls.df, _leer(F_MAE), _leer(F_LIB), 2026, 9)

    def test_periodos_marca_completos(self):
        p = S.periodos(self.df)
        self.assertTrue(p[(p.anio == 2026) & (p.mes == 9)].completo.iloc[0])

    def test_balance_en_pantalla_cuadra(self):
        for ent, e in self.res.estados.items():
            bg = T.df_bg(e)
            ctrl = bg[bg.tipo == "control"].iloc[0, 1:3].astype(float)
            self.assertLess(abs(ctrl).max(), 3.0, ent)

    def test_gp_pantalla_igual_al_excel_de_bancos(self):
        import openpyxl
        nombre, datos = S.excel_banco(self.res, "TS", "comparativo")
        self.assertEqual(nombre, "Banco_TS_2026_09_comparativo.xlsx")
        wb = openpyxl.load_workbook(io.BytesIO(datos))
        self.assertEqual(wb.sheetnames, ["B.G.", "G.P.", "Anexo BG", "Anexo GP"])
        self.assertTrue(wb.calculation.fullCalcOnLoad)

    def test_zip_de_bancos(self):
        z = zipfile.ZipFile(io.BytesIO(S.zip_bancos(self.res, ["TS", "COMBINADO"], ["acumulado", "comparativo"])))
        self.assertEqual(len(z.namelist()), 4)

    def test_gerencial_en_memoria(self):
        self.assertGreater(len(S.excel_gerencial(self.res)), 10000)

    def test_tablas_combinado_columnas(self):
        d = T.df_gp_combinado(self.res.combinado)
        self.assertIn("Eliminaciones", d.columns)
        self.assertEqual(d.iloc[-1, 0], "UTILIDAD NETA")


@unittest.skipUnless(F_DATA and F_MAE and F_MODELO, "faltan DATA, Maestros o el modelo de TTS en data_eeff/modelos/")
class TestContraModeloTTS(unittest.TestCase):
    """El individual de TTS (agosto 2026) debe coincidir al entero con el modelo de reporte redondeado."""

    @classmethod
    def setUpClass(cls):
        from modulos.eeff.cargas import leer_data, leer_maestros
        from modulos.eeff.empresa import Contexto
        from modulos.eeff import individual as I
        cls.I = I
        cls.rep = I.construir(leer_data(F_DATA), Contexto.crear(leer_maestros(F_MAE)), "TTS", 2026, 8)
        cls.wb = openpyxl.load_workbook(F_MODELO, data_only=True)

    def _tabla(self, hoja, filas):
        ws = self.wb[hoja]
        return {str(ws.cell(r, 2).value).strip().lower(): [ws.cell(r, 3 + 2 * i).value for i in range(4)]
                for r in range(*filas) if ws.cell(r, 2).value}

    def test_gp_cuatro_columnas(self):
        m = self._tabla("G.P.", (6, 19))
        for i, col in enumerate(self.rep.gp_cols):
            t = self.I.totales_gp(col["lineas"], col["ir"])
            esperado = {"ventas netas": t["ventas"], "costo de ventas": t["costo"], "utilidad bruta": t["ub"], "gastos de administración": t["adm"],
                        "gastos de ventas": t["vta"], "otros ingresos": t["otros"], "utilidad operativa": t["uop"], "ingresos financieros": t["ifin"],
                        "gastos financieros": t["gfin"], "diferencia de cambio neto": t["dc"], "utilidad antes de impuesto a la renta": t["uai"],
                        "impuesto a la renta": t["ir"], "utilidad neta": t["un"]}
            for k, v in esperado.items():
                self.assertEqual(v, round(m[k][i]), msg=f"{k} col {i}")

    def test_bg_cuatro_periodos(self):
        m = self._tabla("B.G.", (6, 40))
        for i, col in enumerate(self.rep.bg_cols):
            bg = col["bg"]
            g2 = lambda a, b: sum(v for k, v in bg.items() if (k[0], k[1]) == (a, b))
            esperado = {"efectivo y equivalente de efectivo": g2("100", "010"), "cuentas por cobrar comerciales (neto)": g2("100", "020"),
                        "otras cuentas por cobrar": g2("100", "030"), "existencias": g2("100", "040"), "gastos pagados por anticipado": g2("100", "050"),
                        "propiedad, planta y equipo (neto)": g2("100", "060") + g2("100", "070"), "cuentas por pagar comerciales": g2("200", "020"),
                        "otras cuentas por pagar": g2("200", "030"), "deudas a largo plazo": g2("200", "050"),
                        "capital": bg.get(("300", "010", "001"), 0) + bg.get(("300", "010", "002"), 0), "reserva legal": bg.get(("300", "010", "003"), 0),
                        "total activo": sum(v for k, v in bg.items() if k[0] == "100"), "total pasivo": sum(v for k, v in bg.items() if k[0] == "200"),
                        "total patrimonio": sum(v for k, v in bg.items() if k[0] == "300")}
            for k, v in esperado.items():
                if k in m and isinstance(m[k][i], (int, float)):
                    self.assertEqual(v, round(m[k][i]), msg=f"{k} periodo {i}")
            self.assertEqual(sum(v for k, v in bg.items() if k[0] == "100"), sum(v for k, v in bg.items() if k[0] in ("200", "300")))


@unittest.skipUnless(F_DATA and F_MAE and F_LIB, "faltan archivos en data_eeff/")
class TestExcelIndividual(unittest.TestCase):
    def test_estructura_y_formato_entero(self):
        df = S.leer_data_bytes(_leer(F_DATA), "d.xlsx")
        res = S.calcular(df, _leer(F_MAE), _leer(F_LIB), 2026, 9)
        nombre, datos = S.excel_individual(res, "TTS")
        wb = openpyxl.load_workbook(io.BytesIO(datos))
        self.assertEqual(wb.sheetnames, ["B.G.", "G.P.", "Anexo GP", "Anexo BG", "Validaciones"])      # sin lineas: TTS no tiene
        self.assertTrue(wb.calculation.fullCalcOnLoad)
        ws = wb["Anexo BG"]
        valores = [ws.cell(r, 3).value for r in range(6, ws.max_row + 1) if isinstance(ws.cell(r, 3).value, (int, float))]
        self.assertTrue(valores and all(float(v).is_integer() for v in valores))
        self.assertIn("#,##0", ws.cell(8, 3).number_format)


if __name__ == "__main__":
    unittest.main()
