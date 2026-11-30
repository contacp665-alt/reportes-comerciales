"""Capa de servicio para la interfaz: todo recibe/devuelve bytes y DataFrames (sin Streamlit, sin disco)."""
import io
import zipfile
from dataclasses import dataclass, field

import pandas as pd

from . import config as C
from .cargas import leer_data, leer_maestros, leer_libro
from .combinado import combinar
from .empresa import Contexto
from .bancos import estado_banco_desde_individual, estado_banco_combinado, escribir_banco, EstadoBanco
from .excel import escribir
from .individual import construir as construir_individual
from .individual_excel import escribir_individual
from .lineas_negocio import leer_lineas

MIME_XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@dataclass
class Resultado:
    anio: int
    mes: int
    combinado: object
    estados: dict                       # sigla|COMBINADO -> EstadoBanco
    validaciones: list
    faltantes: list = field(default_factory=list)    # empresas sin DATA en el periodo
    individuales: dict = field(default_factory=dict)  # sigla -> ReporteIndividual (soles enteros)
    lineas_cargadas: list = field(default_factory=list)  # siglas con hoja en el archivo de lineas de negocio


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


def calcular(df, maestro_bytes, libro_bytes, anio, mes, lineas_bytes=None):
    """lineas_bytes: archivo de lineas de negocio (opcional; acumulado al mes elegido)."""
    mae = leer_maestros(io.BytesIO(maestro_bytes))
    libro = leer_libro(io.BytesIO(libro_bytes))
    lineas = leer_lineas(lineas_bytes) if lineas_bytes else None
    r = combinar(df, mae, libro, int(anio), int(mes))
    ctx = Contexto.crear(mae)
    estados, indiv, faltantes = {}, {}, []
    for e in C.ORDEN:
        try:
            rep = construir_individual(df, ctx, e, int(anio), int(mes), lineas)
        except ValueError:
            faltantes.append(e)
            continue
        indiv[e] = rep
        estados[e] = estado_banco_desde_individual(rep)
    estados["COMBINADO"] = estado_banco_combinado(r)
    return Resultado(int(anio), int(mes), r, estados, r.validaciones, faltantes, indiv, sorted(lineas) if lineas else [])


def excel_gerencial(res):
    buf = io.BytesIO()
    escribir(res.combinado, buf)
    return buf.getvalue()


def nombre_individual(res, emp):
    return f"EEFF_{emp}_{res.anio}_{res.mes:02d}.xlsx"


def excel_individual(res, emp):
    buf = io.BytesIO()
    escribir_individual(res.individuales[emp], buf)
    return nombre_individual(res, emp), buf.getvalue()


def zip_individuales(res, empresas):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for emp in empresas:
            nombre, datos = excel_individual(res, emp)
            z.writestr(nombre, datos)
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
