"""Capa de servicio para la interfaz: todo recibe/devuelve bytes y DataFrames (sin Streamlit, sin disco)."""
import io
import zipfile
from dataclasses import dataclass, field

import pandas as pd

from . import config as C
from .cargas import leer_data, leer_maestros, leer_libro
from .combinado import combinar
from .empresa import Contexto
from .bancos import estado_banco_empresa, estado_banco_combinado, escribir_banco, EstadoBanco
from .excel import escribir

MIME_XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@dataclass
class Resultado:
    anio: int
    mes: int
    combinado: object
    estados: dict                       # sigla|COMBINADO -> EstadoBanco
    validaciones: list
    faltantes: list = field(default_factory=list)    # empresas sin DATA en el periodo


def leer_data_bytes(contenido, nombre):
    buf = io.BytesIO(contenido)
    buf.name = nombre
    return leer_data(buf)


def periodos(df):
    """Periodos presentes en la DATA con las empresas que traen informacion."""
    g = df.groupby(["YEAR", "MES"])["E"].agg(lambda s: sorted(set(x for x in s if isinstance(x, str))))
    out = pd.DataFrame({"anio": [int(a) for a, _ in g.index], "mes": [int(m) for _, m in g.index], "empresas": g.values})
    out["completo"] = out.empresas.map(lambda x: all(e in x for e in C.ORDEN))
    return out.sort_values(["anio", "mes"]).reset_index(drop=True)


def calcular(df, maestro_bytes, libro_bytes, anio, mes):
    mae = leer_maestros(io.BytesIO(maestro_bytes))
    libro = leer_libro(io.BytesIO(libro_bytes))
    r = combinar(df, mae, libro, int(anio), int(mes))
    ctx = Contexto.crear(mae)
    estados, faltantes = {}, []
    for e in C.ORDEN:
        try:
            estados[e] = estado_banco_empresa(df, ctx, e, int(anio), int(mes))
        except ValueError:
            faltantes.append(e)
    estados["COMBINADO"] = estado_banco_combinado(r)
    return Resultado(int(anio), int(mes), r, estados, r.validaciones, faltantes)


def excel_gerencial(res):
    buf = io.BytesIO()
    escribir(res.combinado, buf)
    return buf.getvalue()


def modalidad_efectiva(e, modalidad):
    return "comparativo" if (modalidad == "comparativo" and e.bg_p is not None and e.gp_p is not None) else "acumulado"


def nombre_banco(res, entidad, modalidad):
    return f"Banco_{entidad}_{res.anio}_{res.mes:02d}_{modalidad}.xlsx"


def excel_banco(res, entidad, modalidad):
    e = res.estados[entidad]
    mod = modalidad_efectiva(e, modalidad)
    buf = io.BytesIO()
    escribir_banco(e, buf, mod)
    return nombre_banco(res, entidad, mod), buf.getvalue()


def zip_bancos(res, entidades, modalidades):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        vistos = set()
        for ent in entidades:
            for mod in modalidades:
                nombre, datos = excel_banco(res, ent, mod)
                if nombre not in vistos:
                    z.writestr(nombre, datos)
                    vistos.add(nombre)
    return buf.getvalue()
