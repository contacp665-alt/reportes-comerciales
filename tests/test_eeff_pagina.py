"""Ejecuta pages/1_Estados_Financieros.py de punta a punta con un Streamlit simulado (sin servidor).
Detecta errores de nombres, tipos y flujo; no valida el aspecto visual. Se omite si faltan los archivos en data_eeff/."""
import os, runpy, sys, types, unittest
import eeff_helpers as H


def _leer(ruta):
    with open(ruta, "rb") as f:
        return f.read()

F_DATA = H.buscar("Data general.xlsx", "Data_general.xlsx")
F_MAE = H.buscar("Maestros.xlsx")
F_LIB = H.buscar("Eliminaciones.xlsx", "Data_para_consolidacion_eliminaciones.xlsx")
PAGINA = os.path.join(H.RAIZ, "pages", "1_Estados_Financieros.py")


class _Stop(Exception):
    pass


class _Ctx:
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def __getattr__(self, n):
        return _Fn(n, self)


class _Fn:
    def __init__(self, n, reg):
        self.n, self.reg = n, reg

    def __call__(self, *a, **k):
        return _Ctx()


class _Upload:
    def __init__(self, ruta):
        self.name = os.path.basename(ruta)
        self._b = _leer(ruta)

    def getvalue(self):
        return self._b


class FakeSt(types.ModuleType):
    def __init__(self, uploads, clicks=True, password=None, respuestas=None):
        super().__init__("streamlit")
        self.uploads, self.clicks, self.password = uploads, clicks, password
        self.respuestas = respuestas or {}
        self.calls = {"download_button": [], "dataframe": [], "error": [], "warning": [], "metric": [], "code": []}
        self.session_state = {}
        self.sidebar = self
        self.secrets = types.SimpleNamespace(get=lambda k, d=None: password if k == "EEFF_PASSWORD" else d)

    def cache_data(self, *a, **k):
        if a and callable(a[0]):
            return a[0]
        return lambda f: f

    def file_uploader(self, label, type=None, key=None, **k):
        return self.uploads.get(key)

    def selectbox(self, label, options, index=0, format_func=None, key=None, **k):
        return list(options)[index]

    def multiselect(self, label, options, default=None, key=None, **k):
        return self.respuestas.get(key, list(default or []))

    def radio(self, label, options, index=0, key=None, **k):
        return self.respuestas.get(key, list(options)[index])

    def text_input(self, *a, **k):
        return ""

    def button(self, *a, **k):
        return self.clicks and not k.get("disabled")

    def tabs(self, nombres):
        return [_Ctx() for _ in nombres]

    def columns(self, n):
        return [_Ctx() for _ in range(n if isinstance(n, int) else len(n))]

    def expander(self, *a, **k):
        return _Ctx()

    def stop(self):
        raise _Stop()

    def metric(self, *a, **k):
        self.calls["metric"].append(a)

    def dataframe(self, df, **k):
        self.calls["dataframe"].append(df)

    def download_button(self, label, data, **k):
        self.calls["download_button"].append((label, len(data), k.get("file_name")))

    def code(self, *a, **k):
        self.calls["code"].append(a)

    def error(self, *a, **k):
        self.calls["error"].append(a)

    def warning(self, *a, **k):
        self.calls["warning"].append(a)

    def __getattr__(self, n):
        if n.startswith("__"):
            raise AttributeError(n)
        return _Fn(n, self)


def ejecutar(fake):
    anterior = sys.modules.get("streamlit")
    sys.modules["streamlit"] = fake
    try:
        runpy.run_path(PAGINA, run_name="__main__")
    except _Stop:
        pass
    finally:
        if anterior is None:
            sys.modules.pop("streamlit", None)
        else:
            sys.modules["streamlit"] = anterior
    return fake


class TestPaginaVersionMezclada(unittest.TestCase):
    """Si el servicio desplegado es de una version anterior, la pagina lo explica en vez de fallar con un TypeError."""

    def test_servicio_antiguo_muestra_mensaje_con_archivos_a_subir(self):
        from modulos.eeff import servicio
        original = servicio.calcular
        servicio.calcular = lambda df, maestro, libro, anio, mes: None      # firma antigua (5 argumentos)
        try:
            f = ejecutar(FakeSt({}))
        finally:
            servicio.calcular = original
        textos = [str(c) for c in f.calls["error"]]
        self.assertTrue(any("Versión incompleta" in t and "modulos/eeff" in t for t in textos), textos)
        self.assertEqual(f.calls["dataframe"], [])

    def test_con_la_version_correcta_no_hay_aviso(self):
        f = ejecutar(FakeSt({}))
        self.assertFalse(any("Versión incompleta" in str(c) for c in f.calls["error"]))
        self.assertTrue(f.calls["code"] == [] if "code" in f.calls else True)


class TestPaginaSinArchivos(unittest.TestCase):
    def test_sin_archivos_pide_subirlos_y_no_falla(self):
        f = ejecutar(FakeSt({}))
        self.assertEqual(f.calls["error"], [])

    def test_con_contrasena_configurada_bloquea_sin_ingreso(self):
        f = ejecutar(FakeSt({}, password="secreta"))
        self.assertEqual(f.calls["dataframe"], [])


@unittest.skipUnless(F_DATA and F_MAE and F_LIB, "faltan archivos en data_eeff/")
class TestPaginaConArchivos(unittest.TestCase):
    def test_flujo_completo_genera_tablas_y_descargas(self):
        up = {"eeff_data": _Upload(F_DATA), "eeff_maestro": _Upload(F_MAE), "eeff_libro": _Upload(F_LIB)}
        f = ejecutar(FakeSt(up))
        self.assertEqual(f.calls["error"], [], msg=str(f.calls["error"]))
        self.assertGreater(len(f.calls["dataframe"]), 8)                 # balances, resultados, anexos, validaciones
        nombres = [c[2] for c in f.calls["download_button"]]
        self.assertTrue(any(n.startswith("Combinado_2026_09") for n in nombres), nombres)
        self.assertTrue(any(n.startswith("Banco_COMBINADO_2026_09") for n in nombres), nombres)
        for _, tam, _ in f.calls["download_button"]:
            self.assertGreater(tam, 5000)

    def test_individual_con_lineas_de_negocio(self):
        F_LIN = H.buscar("Lineas*.xlsx", "Líneas*.xlsx")
        if not F_LIN:
            self.skipTest("falta el archivo de lineas de negocio en data_eeff/")
        up = {"eeff_data": _Upload(F_DATA), "eeff_maestro": _Upload(F_MAE), "eeff_libro": _Upload(F_LIB), "eeff_lineas": _Upload(F_LIN)}
        f = ejecutar(FakeSt(up, respuestas={"eeff_tipo": "Individual", "eeff_emp_ger": ["IS", "TS"]}))
        self.assertEqual(f.calls["error"], [], msg=str(f.calls["error"]))
        nombres = [c[2] for c in f.calls["download_button"]]
        self.assertTrue(any(n.startswith("EEFF_individuales_2026_09") and n.endswith(".zip") for n in nombres), nombres)

    def test_individual_una_empresa_baja_un_xlsx(self):
        up = {"eeff_data": _Upload(F_DATA), "eeff_maestro": _Upload(F_MAE), "eeff_libro": _Upload(F_LIB)}
        f = ejecutar(FakeSt(up, respuestas={"eeff_tipo": "Individual", "eeff_emp_ger": ["TTS"]}))
        nombres = [c[2] for c in f.calls["download_button"]]
        self.assertIn("EEFF_TTS_2026_09.xlsx", nombres)

    def test_archivo_equivocado_muestra_error_claro(self):
        mal = _Upload(F_MAE)                               # Maestros subido como DATA
        up = {"eeff_data": mal, "eeff_maestro": _Upload(F_MAE), "eeff_libro": _Upload(F_LIB)}
        f = ejecutar(FakeSt(up))
        self.assertTrue(f.calls["error"])


if __name__ == "__main__":
    unittest.main()
