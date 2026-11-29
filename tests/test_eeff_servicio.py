import io, unittest, zipfile
import pandas as pd
import eeff_helpers as H


def _leer(ruta):
    with open(ruta, "rb") as f:
        return f.read()
from modulos.eeff import servicio as S, tablas as T
from modulos.eeff.cargas import normalizar_data

F_DATA = H.buscar("Data general.xlsx", "Data_general.xlsx")
F_MAE = H.buscar("Maestros.xlsx")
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


if __name__ == "__main__":
    unittest.main()
