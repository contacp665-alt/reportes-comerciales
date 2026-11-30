# Estados Financieros del grupo (página `Estados Financieros`)

Página nueva, **independiente de los archivos de ventas**. Streamlit la muestra automáticamente en el menú lateral porque está en `pages/`.
El panel de ventas (`app.py` y sus módulos) **no se modificó**.

## Qué hace
Sube 3 archivos, elige año y mes, y obtiene en pantalla y en Excel:
- **Combinado** (suma de las 6 empresas + eliminaciones): Balance General, Estado de Resultados, detalle por empresa y eliminaciones.
- **Individual** por empresa (con sus reglas de presentación).
- **Anexos** del B.G. (jerarquía por `" - "`) y del G.P.
- **Validaciones** (cuadres, alertas) y libro de eliminaciones.
- **Descargas**: Excel gerencial del combinado y **reportes para bancos** (soles; individual y combinado; modalidad *acumulado* o *comparativo*).

| Archivo | Contenido |
|---|---|
| DATA contable | `.xlsx` o `.parquet` con las 6 empresas (EMPRESA, YEAR, MES, CUENTA, ACUM SOLES, MES SOLES, ACUM DOLARES, MES DOLARES) |
| Maestros | `Maestros.xlsx`: plan común, grupos y amarres de B.G. y G.P. (+ hoja opcional `Presentacion`) |
| Libro de eliminaciones | Compras/gastos y ventas entre relacionadas del mes (con el mismo año anterior) |
| Líneas de negocio *(opcional)* | `.xlsx` con una hoja por empresa (**IS, RS, TS**): ventas y costo de ventas por línea, **acumulado al mes elegido** |

Solo se ofrecen los periodos en que la DATA trae **las 6 empresas**; los demás se omiten y se avisa.

## Cifras en soles enteros
Todos los estados (en pantalla y en Excel) están redondeados a soles enteros con el criterio del modelo de reporte individual:
- Cada rubro se redondea **como total** y el ajuste se reparte entre sus líneas por mayor resto; los totales son sumas exactas.
- **Balance**: Patrimonio = Activo − Pasivo. El *resultado del periodo* es la utilidad neta del G.P. y el ajuste de redondeo queda en *Resultados Acumulados* (se informa en Validaciones).
- Validado contra el reporte de TTS de agosto 2026: B.G. y G.P. en los 4 periodos coinciden al entero.

## Líneas de negocio: dónde se cargan cada mes
En la barra lateral, **«Líneas de negocio – IS, RS, TS»** (junto a los otros 3 archivos). El archivo no trae periodo: sube cada mes la versión
**acumulada al mes elegido** (para octubre, el acumulado a octubre). La página lo comprueba: si las ventas o el costo por línea no suman
lo que muestra el G.P., marca ERROR y avisa que probablemente es de otro periodo.
Se usa en el reporte individual (hoja *Líneas función*) y en la pestaña *Individual → Líneas de negocio*.
TTS, CP y TH aún no tienen reparto por línea (requiere su cuadro de distribución).

## Descargas
- **Gerencial combinado** y **gerencial individual** (una o varias empresas; varias = `.zip`).
  El individual sigue el formato del modelo: B.G. y G.P. a 4 periodos con %, Líneas función, Anexo GP, Anexo BG y Validaciones.
- **Bancos**: B.G. y G.P. por función con anexos, individual o combinado, modalidad acumulado o comparativo.

## Qué se agregó al repositorio
```
pages/1_Estados_Financieros.py      página de Streamlit (solo interfaz)
modulos/eeff/                       motor contable (sin Streamlit)
  config.py  cargas.py  resultados.py  situacion.py  presentacion.py  empresa.py
  eliminaciones.py  jerarquia.py  combinado.py  bancos.py  excel.py
  redondeo.py  individual.py  individual_excel.py  lineas_negocio.py
  servicio.py  tablas.py  __main__.py
herramientas/agregar_hoja_presentacion.py
tests/eeff_helpers.py  tests/test_eeff_*.py
docs/ESTADOS_FINANCIEROS.md
```
Se modificaron solo: `requirements.txt` (+`jinja2`), `.gitignore` (+`data_eeff/`, `output/`) y `README_MEJORAS.md` (un párrafo).

## Seguridad y datos
- Los archivos se procesan **en memoria**: no se escriben a disco ni al repositorio. Aun así, al subirlos viajan al servidor donde corre la app (Streamlit Cloud).
- **Contraseña**: en *App → Settings → Secrets* agrega `EEFF_PASSWORD = "tu_clave"`. Sin esa clave, la página muestra un aviso de que no está protegida.
- **Acceso a la app**: en *Settings → Sharing* restringe quién puede abrirla (por defecto una app publicada es accesible por su enlace).
- Antes de usarla con cifras reales, confirma con Sistemas la política de subir información financiera a un servicio externo.
- `data_eeff/` y `output/` están en `.gitignore`. Las pruebas de regresión leen `data_eeff/`; sin esa carpeta se omiten solas.

## Reglas de presentación por empresa (hoja `Presentacion`)
Sin la hoja se usan las reglas por defecto (TS: anticipo de S/ 500 mil e ITAN; TTS y combinado: anticipos a proveedores). Para editarlas:
```
python herramientas/agregar_hoja_presentacion.py data_eeff/Maestros.xlsx data_eeff/Maestros_con_Presentacion.xlsx
```
y sube esa copia como Maestros. Cada fila: `empresa, tipo, origen, contra, condicion, destino, etiqueta, desde, hasta, activo, nota`.

## Subir a GitHub desde el navegador (sin instalar nada)
1. Cambia a la rama **pruebas** (o créala desde `main`).
2. *Add file → Upload files* y arrastra las carpetas `pages/`, `modulos/eeff/`, `herramientas/`, `docs/` y los archivos nuevos de `tests/`. GitHub conserva la estructura de carpetas.
3. Edita en el navegador `requirements.txt`, `.gitignore` y `README_MEJORAS.md` con los cambios indicados arriba (3 líneas en total más el párrafo del README).
4. *Commit* en `pruebas`, despliega esa rama en una app aparte en Streamlit Cloud y prueba con datos reales.
5. Si todo cuadra, abre un *Pull request* `pruebas → main`.

## Pruebas
```
python -m unittest discover -s tests
```
Corren las pruebas de prorrateo existentes y las de Estados Financieros (unitarias siempre; regresión, servicio y página si existe `data_eeff/`).

## Pendiente / fuera de alcance
Del modelo individual anterior aún no están: hoja *Análisis*, *KPIs*, *Gráficos*, versiones en dólares y *Naturaleza*. Tampoco el reparto por línea de TTS, CP y TH (necesita su cuadro de distribución) ni el caso diciembre completo.
