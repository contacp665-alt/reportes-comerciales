"""Jerarquia del Anexo BG a partir del separador ' - ' en el concepto."""
import re

SEP = " - "


def limpiar(txt):
    return re.sub(r"\s+", " ", str(txt)).strip().rstrip("-").strip()


def dividir(concepto):
    """('Cta. Corriente - Banco X') -> ('Cta. Corriente', 'Banco X'); sin separador -> (None, concepto)."""
    c = limpiar(concepto)
    if SEP in c:
        rubro, det = c.split(SEP, 1)
        return rubro.strip(), det.strip()
    return None, c


def construir(lineas):
    """lineas: lista ordenada de (clave, concepto, valor).
    Devuelve filas: dict(tipo, nivel, texto, claves, valor) con tipo en {'rubro','detalle','linea'}.
    - Se agrupa por rubro (no por contiguidad); el encabezado va donde aparece por primera vez.
    - Un rubro con un solo detalle se muestra como una linea 'Rubro - detalle'.
    - Conceptos repetidos dentro del mismo grupo se suman."""
    orden, rubros, simples = [], {}, {}
    for clave, concepto, valor in lineas:
        rubro, det = dividir(concepto)
        if rubro is None:
            if det not in simples:
                simples[det] = {"claves": [], "valor": 0.0}
                orden.append(("linea", det))
            simples[det]["claves"].append(clave)
            simples[det]["valor"] += valor
        else:
            if rubro not in rubros:
                rubros[rubro] = {}
                orden.append(("rubro", rubro))
            d = rubros[rubro].setdefault(det, {"claves": [], "valor": 0.0})
            d["claves"].append(clave)
            d["valor"] += valor
    filas = []
    for tipo, nombre in orden:
        if tipo == "linea":
            s = simples[nombre]
            filas.append(dict(tipo="linea", nivel=0, texto=nombre, claves=s["claves"], valor=s["valor"]))
        else:
            dets = rubros[nombre]
            if len(dets) == 1:
                (det, d), = dets.items()
                filas.append(dict(tipo="linea", nivel=0, texto=f"{nombre}{SEP}{det}", claves=d["claves"], valor=d["valor"]))
            else:
                filas.append(dict(tipo="rubro", nivel=0, texto=nombre,
                                  claves=[c for d in dets.values() for c in d["claves"]],
                                  valor=sum(d["valor"] for d in dets.values())))
                for det, d in dets.items():
                    filas.append(dict(tipo="detalle", nivel=1, texto=det, claves=d["claves"], valor=d["valor"]))
    return filas
