import argparse, os, sys
from .cargas import leer_data, leer_maestros, leer_libro
from .combinado import combinar
from .excel import escribir
from .bancos import generar_bancos


def main(argv=None):
    ap = argparse.ArgumentParser(prog="eeffc", description="Balance y Estado de Resultados combinados del grupo")
    ap.add_argument("--anio", type=int, required=True)
    ap.add_argument("--mes", type=int, required=True)
    ap.add_argument("--data", default="data_eeff/Data general.xlsx")
    ap.add_argument("--maestro", default="data_eeff/Maestros.xlsx")
    ap.add_argument("--eliminaciones", default="data_eeff/Eliminaciones.xlsx")
    ap.add_argument("--salida", default=None, help="Excel gerencial del combinado")
    ap.add_argument("--bancos", action="store_true", help="Genera ademas los reportes para bancos (soles)")
    ap.add_argument("--solo-bancos", action="store_true", help="Solo reportes para bancos")
    ap.add_argument("--modalidad", choices=["acumulado", "comparativo", "ambas"], default="ambas")
    ap.add_argument("--entidades", default=None, help="Lista separada por comas, p.ej. CP,TS,COMBINADO (por defecto: las 6 y el combinado)")
    ap.add_argument("--carpeta-bancos", default="output/bancos")
    a = ap.parse_args(argv)
    df, mae, lib = leer_data(a.data), leer_maestros(a.maestro), leer_libro(a.eliminaciones)
    r = combinar(df, mae, lib, a.anio, a.mes)
    if not a.solo_bancos:
        salida = a.salida or f"output/Combinado_{a.anio}_{a.mes:02d}.xlsx"
        os.makedirs(os.path.dirname(salida) or ".", exist_ok=True)
        escribir(r, salida)
        print(f"Generado: {salida}")
    if a.bancos or a.solo_bancos:
        mods = ("acumulado", "comparativo") if a.modalidad == "ambas" else (a.modalidad,)
        ents = a.entidades.split(",") if a.entidades else None
        for f in generar_bancos(df, mae, lib, a.anio, a.mes, a.carpeta_bancos, ents, mods, combinado=r):
            print(f"Generado: {f}")
    err = [v for v in r.actual.validaciones if v["estado"] == "ERROR"]
    alt = [v for v in r.validaciones if v["estado"] == "ALERTA"]
    print(f"errores: {len(err)} | alertas: {len(alt)}")
    for v in err:
        print("  ERROR:", v["check"], v["detalle"])
    return 1 if err else 0


if __name__ == "__main__":
    sys.exit(main())
