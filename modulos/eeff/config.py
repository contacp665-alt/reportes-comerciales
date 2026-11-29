"""Parametros del grupo. Todo lo que es 'regla de negocio' vive aqui, no en el codigo."""

EMPRESAS = {  # codigo en la DATA -> sigla
    "01000000": "RS", "02000000": "TS", "03000000": "IS",
    "05000000": "CP", "06000000": "TTS", "07000000": "TH",
}
ORDEN = ["CP", "IS", "RS", "TH", "TS", "TTS"]

NOMBRES_VENDEDOR = {  # nombre en el libro de eliminaciones -> sigla
    "CONSORCIO PERUANO DE LLANTAS S.A.C.": "CP", "INDUSTRIAL EL SOL S.A.C.": "IS",
    "REENCAUCHADORA EL SOL S.A.C.": "RS", "TH CORP S.A.C": "TH",
    "TIRE SOL S.A.C.": "TS", "TRUCK TIRE SERVICE S.A.C.": "TTS",
}

IR_TASA = 0.295            # enero-noviembre: devengo en memoria sobre CTA_IR_PASIVO
CTA_IR_PASIVO = "401711"
PREFIJO_IR_RESULTADOS = "88"   # diciembre / inyeccion manual: asientos reales (881111 + 882111)

TOL_REPORTE = 2.0          # tolerancia (soles) contra reportes redondeados (por linea)
TOL_TOTAL = 3.0            # tolerancia en totales de reportes (suma de redondeos de varias lineas)
TOL_ELIM = 0.5             # tolerancia de cuadre del libro de eliminaciones

# Eliminaciones de balance entre relacionadas (se eliminan por el menor de ambos saldos)
CTAS_CXC_VINC = ("131211", "131212")
CTAS_CXP_VINC = ("431211", "431212")
CTAS_DIVIDENDOS = ("163311",)
CTAS_ANTICIPOS_RELAC = ("132111",)

# Reglas de presentacion por defecto. Se pueden sobreescribir con la hoja `Presentacion` del Maestro.
# tipos: REUBICAR_CUENTA (cuentas -> grupo destino), REUBICAR_GRUPO (grupo -> grupo destino),
#        COMPENSAR (cuenta del activo contra cuenta del pasivo, por el menor monto)
PRESENTACION_DEFECTO = [
    {"empresa": "TS", "tipo": "REUBICAR_CUENTA", "origen": "132111", "contra": "", "condicion": "DEUDOR",
     "destino": "100-030-900", "etiqueta": "Anticipos a relacionadas", "desde": "", "hasta": "", "activo": "SI",
     "nota": "Anticipo de S/ 500 mil: en la DATA queda dentro de CxP vinculadas; el reporte de TS lo muestra en otras CxC. Revisar origen."},
    {"empresa": "TS", "tipo": "COMPENSAR", "origen": "401861", "contra": "401711", "condicion": "",
     "destino": "", "etiqueta": "ITAN contra IR por pagar", "desde": "", "hasta": "", "activo": "SI",
     "nota": "TS compensa el ITAN (credito) contra el IR por pagar; las demas empresas lo muestran como credito tributario."},
    {"empresa": "TTS", "tipo": "REUBICAR_GRUPO", "origen": "100-040-008", "contra": "", "condicion": "",
     "destino": "100-050-900", "etiqueta": "Anticipos a proveedores", "desde": "", "hasta": "", "activo": "SI",
     "nota": "TTS muestra los anticipos otorgados (422111) en gastos contratados por anticipado."},
    {"empresa": "COMBINADO", "tipo": "REUBICAR_GRUPO", "origen": "100-040-008", "contra": "", "condicion": "",
     "destino": "100-050-900", "etiqueta": "Anticipos a proveedores", "desde": "", "hasta": "", "activo": "SI",
     "nota": "El maestro lo ubica en Existencias; el combinado lo presenta en gastos contratados por anticipado."},
]

# Diferencia residual entre CxC y CxP vinculadas tras netear (se informa por moneda, nunca se fuerza)
AJUSTE_COMBINACION = {
    "etiqueta": "Ajuste por combinacion",
    "activo": {"MN": ("100", "020", "901"), "ME": ("100", "020", "902")},
    "pasivo": {"MN": ("200", "020", "901"), "ME": ("200", "020", "902")},
}
# Rubros del B.G. fusionados SOLO en el combinado (los individuales muestran intangibles aparte)
FUSION_G2_COMBINADO = {("100", "070"): ("100", "060")}
NOTA_DIVIDENDOS = "Dividendos por cobrar a accionistas personas naturales (fuera del grupo): no se eliminan y quedan expuestos."

# Reglas de eliminacion para cuentas que no son gasto/compra pero se eliminaron contra gasto
ELIM_REGLAS = [
    {"prefijo": "24", "tratamiento": "ERROR_ORIGEN_PROVISION", "umbral": 50000.0,
     "nota": "Compra registrada en existencias en lugar de la 60; corregir en origen."},
    {"prefijo": "25", "tratamiento": "ERROR_ORIGEN_PROVISION", "umbral": 50000.0,
     "nota": "Compra registrada en existencias en lugar de la 60; corregir en origen."},
    {"prefijo": "33", "tratamiento": "SIMPLIFICADO_COMO_DEPRECIACION", "umbral": 50000.0,
     "nota": "Activo fijo tratado como depreciacion por inmaterialidad; no es el tratamiento tecnico."},
]
