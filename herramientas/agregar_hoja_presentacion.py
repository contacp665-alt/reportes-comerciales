"""Agrega la hoja `Presentacion` a una copia de tu Maestros.xlsx, con las reglas actuales como filas editables.
Uso:  python herramientas/agregar_hoja_presentacion.py data_eeff/Maestros.xlsx data_eeff/Maestros_con_Presentacion.xlsx
No modifica el archivo original. Edita las filas (o pon activo=NO) y usa la copia como --maestro."""
import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.comments import Comment
from modulos.eeff import config as C
from modulos.eeff.presentacion import COLUMNAS

AYUDA = {
    "empresa": "Sigla (CP, IS, RS, TH, TS, TTS), COMBINADO o * (todas).",
    "tipo": "REUBICAR_CUENTA | REUBICAR_GRUPO | COMPENSAR",
    "origen": "Cuentas separadas por coma (REUBICAR_CUENTA, COMPENSAR: cuenta del activo) o grupo 100-040-008 (REUBICAR_GRUPO).",
    "contra": "Solo COMPENSAR: cuenta del pasivo contra la que se compensa.",
    "condicion": "DEUDOR | ACREEDOR | vacio. Solo mueve la cuenta si su saldo tiene ese signo.",
    "destino": "Grupo destino g1-g2-g3 (use un g3 libre, p.ej. 900, para una linea nueva).",
    "etiqueta": "Texto que se muestra en el Anexo BG para la linea nueva.",
    "desde": "Vigencia desde, formato AAAA-MM (vacio = siempre).",
    "hasta": "Vigencia hasta, formato AAAA-MM (vacio = siempre).",
    "activo": "SI | NO",
    "nota": "Motivo de la regla.",
}


def main(origen, destino):
    wb = openpyxl.load_workbook(origen)
    if "Presentacion" in wb.sheetnames:
        raise SystemExit("El Maestro ya tiene hoja Presentacion; no se modifica.")
    ws = wb.create_sheet("Presentacion")
    for i, c in enumerate(COLUMNAS, 1):
        x = ws.cell(1, i, c)
        x.font, x.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1F3864")
        x.comment = Comment(AYUDA[c], "eeffc")
    for r, regla in enumerate(C.PRESENTACION_DEFECTO, 2):
        for i, c in enumerate(COLUMNAS, 1):
            ws.cell(r, i, regla.get(c, ""))
    for i, w in enumerate((12, 18, 22, 12, 11, 14, 28, 9, 9, 8, 90), 1):
        ws.column_dimensions[openpyxl.utils.get_column_letter(i)].width = w
    ws.freeze_panes = "A2"
    wb.save(destino)
    print("Generado:", destino)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    main(sys.argv[1], sys.argv[2])
