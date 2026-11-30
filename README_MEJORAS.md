# Sistema de Reportes Comerciales – versión mejorada

## Cambios incluidos

- Carga centralizada de Ventas Histórico, Tipo de Cambio, Maestro de Ítems y Kardex en la barra lateral.
- El Kardex se procesa una sola vez por sesión y se comparte con los módulos que lo necesitan; no se escribe a disco ni se persiste en GitHub.
- El módulo Resumen Anual incorpora matrices mensuales de unidades vendidas, unidades despachadas y unidades producidas, además de las matrices monetarias existentes.
- El cruce mensual de ventas y costo distribuye la venta reconocida por documento/ítem entre los meses según el despacho registrado, manteniendo el total reconocido por la regla de prorrateo del módulo Kardex.
- El módulo Producción vs. Costo vs. Venta aplica la misma regla de reconocimiento proporcional a las ventas vinculadas con el despacho.
- El informe PDF incorpora Top 4 productos por cada Tipo de Venta, ordenados por importe y mostrando unidades como métrica adicional.
- El análisis narrativo del PDF intenta primero Gemini, utiliza OpenAI como respaldo y conserva el diagnóstico local si ambos proveedores no están disponibles.
- El campo `ItemTipo` del Maestro se toma como descripción del artículo cuando no existe una columna `Descripcion`.
- Nuevo módulo de exportación de tablas a un solo libro Excel, con selección de Tipos de Venta y selección de tablas individuales o todas. El filtro de este exportador no modifica las vistas de los otros módulos.
- El libro utiliza los nombres de hojas del archivo modelo `Modelos_Tablas_Sistema_Reportes.xlsx` y formato de encabezados, secciones, totales y formatos numéricos.

## Ejecución

Instalar las dependencias de `requirements.txt` y ejecutar:

```bash
streamlit run app.py
```

El archivo `pyarrow` ya está declarado en `requirements.txt`, necesario para leer los archivos Parquet.

## Configuración de IA en Streamlit

El PDF intenta Gemini primero y OpenAI como alternativa. En Streamlit Cloud, abre **App → Settings → Secrets** y agrega las claves correspondientes:

```toml
GEMINI_API_KEY = "tu_clave_de_gemini"
OPENAI_API_KEY = "tu_clave_de_openai"
OPENAI_MODEL = "gpt-5.5"
```

También puedes configurar solo `OPENAI_API_KEY`; si Gemini no tiene clave, el sistema pasará directamente a OpenAI. `OPENAI_MODEL` es opcional y permite cambiar el modelo si tu cuenta no tiene habilitado el valor predeterminado. Nunca coloques las claves en el código ni las subas a GitHub. Para pruebas locales, usa `.streamlit/secrets.toml` y mantenlo fuera del repositorio.

## Pruebas

Las pruebas de la regla de prorrateo se ejecutan con:

```bash
python -m unittest discover -s tests
```

## Consideración de validación

La lógica de conversión de moneda y el cruce principal de Kardex se conservaron. La nueva distribución mensual y el prorrateo de producción se probaron con casos sintéticos. Antes de publicar en producción, se recomienda comparar los totales con el Excel de control usando los Parquet reales.

## Estados Financieros (módulo nuevo)

Se agregó la página `pages/1_Estados_Financieros.py` y el motor `modulos/eeff/`: balance y resultados individuales y combinados del grupo,
Anexos, validaciones y descargas (gerencial y para bancos). No depende de los archivos de ventas y no modifica el panel existente.
Detalle de uso, seguridad y publicación en `docs/ESTADOS_FINANCIEROS.md`. Los datos contables van en `data_eeff/` (ignorada por git) solo para pruebas locales.
