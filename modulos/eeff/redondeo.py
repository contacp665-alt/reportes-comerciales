"""Redondeo de los estados a soles enteros, con totales que suman exacto.
- Cada linea se redondea (mitad hacia arriba, como Excel); los totales son sumas de lineas ya redondeadas.
- Balance: la diferencia de redondeo se absorbe en Resultados Acumulados; el resultado del ejercicio es la utilidad neta del G.P.
- Reparto entre lineas de negocio: metodo del mayor resto (la suma de las lineas es exactamente el total)."""
from decimal import Decimal, ROUND_HALF_UP

K_RES_EJERCICIO = ("300", "010", "900")
K_RES_ACUM = ("300", "010", "004")


def rnd(x):
    """Redondeo a entero, mitad lejos de cero (igual que ROUND de Excel)."""
    d = Decimal(str(float(x)))
    return int(d.quantize(Decimal("1"), rounding=ROUND_HALF_UP)) if d >= 0 else -int((-d).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def redondear_lineas(d):
    return {k: rnd(v) for k, v in dict(d).items()}


def repartir(total, pesos):
    """Reparte un entero 'total' en enteros proporcionales a 'pesos' (mayor resto). Suma exacta.
    Si los pesos suman 0 se reparte en partes iguales."""
    n = len(pesos)
    if n == 0:
        return []
    s = float(sum(pesos))
    if abs(s) < 1e-9:
        pesos, s = [1.0] * n, float(n)
    cuotas = [total * (p / s) for p in pesos]
    base = [int(c // 1) if total >= 0 else -int((-c) // 1) for c in cuotas]
    resto = int(total - sum(base))
    orden = sorted(range(n), key=lambda i: -(abs(cuotas[i] - base[i])))
    paso = 1 if resto > 0 else -1
    for i in orden[:abs(resto)]:
        base[i] += paso
    return base


def mayor_resto(total, valores):
    """Reparte el entero 'total' entre lineas con valores reales: cada linea empieza en su piso y el faltante
    se asigna a las de mayor parte decimal. La suma de las lineas es exactamente 'total'."""
    import math
    valores = [float(v) for v in valores]
    n = len(valores)
    if n == 0:
        return []
    base = [math.floor(v) for v in valores]
    frac = [v - b for v, b in zip(valores, base)]
    falta = int(total) - sum(base)
    orden = sorted(range(n), key=lambda i: (-frac[i], i))
    i = 0
    while falta > 0:
        base[orden[i % n]] += 1
        falta -= 1
        i += 1
    orden = orden[::-1]
    i = 0
    while falta < 0:
        base[orden[i % n]] -= 1
        falta += 1
        i += 1
    return base


def redondear_gp(lineas, ir):
    """lineas: clave -> valor (signo de reporte). ir: IR (gasto positivo).
    Cada seccion se redondea como total y sus lineas se ajustan por mayor resto. Devuelve (dict enteros, ir entero)."""
    from .resultados import seccion
    por = {}
    for k, v in dict(lineas).items():
        por.setdefault(seccion(k), []).append(k)
    out = {}
    for sec, ks in por.items():
        vals = [float(lineas[k]) for k in ks]
        for k, v in zip(ks, mayor_resto(rnd(sum(vals)), vals)):
            out[k] = v
    return out, rnd(ir)


def suma_g1(d, g1):
    return sum(v for k, v in d.items() if k[0] == g1)


# grupos de patrimonio con presentacion propia
K_CAPITAL = [("300", "010", "001"), ("300", "010", "002")]
K_RESERVA = [("300", "010", "003")]


def redondear_bg(bg, utilidad_neta, k_ej=K_RES_EJERCICIO):
    """bg: clave -> saldo natural sin redondear (puede incluir k_ej). utilidad_neta: UTILIDAD NETA entera del G.P. del periodo.
    - Activo y pasivo: cada rubro (Grupo 2) se redondea como total y sus lineas se ajustan por mayor resto.
    - Patrimonio = Activo - Pasivo. El resultado del ejercicio es la utilidad neta del G.P.; el ajuste de redondeo queda en
      Resultados Acumulados (lineas 004 y 005, por mayor resto).
    Devuelve (dict de enteros, ajuste absorbido en Resultados Acumulados)."""
    bg = {k: float(v) for k, v in dict(bg).items() if k != k_ej}
    por = {}
    for k in bg:
        if k[0] in ("100", "200"):
            por.setdefault((k[0], k[1]), []).append(k)
    r = {}
    for g2, ks in por.items():
        vals = [bg[k] for k in ks]
        for k, v in zip(ks, mayor_resto(rnd(sum(vals)), vals)):
            r[k] = v
    act, pas = suma_g1(r, "100"), suma_g1(r, "200")
    pat = act - pas
    fijos = {k: rnd(v) for k, v in bg.items() if k[0] == "300" and k[2] in ("001", "002", "003")}
    r.update(fijos)
    otros = [k for k in bg if k[0] == "300" and k not in fijos and k[2] not in ("004", "005")]
    r.update({k: rnd(bg[k]) for k in otros})
    r[k_ej] = int(utilidad_neta)
    ra = [k for k in (("300", "010", "004"), ("300", "010", "005")) if k in bg]
    resto = pat - sum(v for k, v in r.items() if k[0] == "300")
    if ra:
        for k, v in zip(ra, mayor_resto(resto, [bg[k] for k in ra])):
            r[k] = v
    else:
        r[("300", "010", "004")] = resto
    natural = sum(rnd(bg[k]) for k in ra) + int(utilidad_neta)
    return r, int(resto + int(utilidad_neta) - natural)
