# Lluvia satelital frente a estaciones en la cuenca del Mantaro, 2017–2025

¿Cuánto se aleja CHIRPS de las estaciones del Mantaro? Este repositorio contiene el código, los datos procesados que se pueden redistribuir, las figuras y el explorador interactivo del caso. Página del caso: <https://mytnature.com/lab-lluvia-mantaro.html>.

## Resultados

- CHIRPS cubre la cuenca con 1 147 píxeles de unos 5,4 km; las 15 estaciones de SENAMHI caen en 15 de ellos. En la franja oriental, donde el satélite da más de 1 200 mm al año, no hay ninguna estación.
- CHIRPS v2 acierta entre el 46 y el 50 % de los días con lluvia; v3 SAT, entre el 54 y el 69 %, con menos falsas alarmas. En totales mensuales las dos versiones tienen un desempeño similar y aciertan en estaciones distintas.
- Un factor mensual calibrado con cuatro años de la estación del sitio baja el sesgo de CHIRPS v2 de 14 % a 9 %. El factor de las estaciones vecinas no mejora el resultado: el error cambia de signo de un sitio a otro.

v3 SAT y v3 RNL son las dos versiones diarias de CHIRPS v3: reparten el total de cada cinco días entre los días según la lluvia diaria del satélite IMERG (SAT) o del reanálisis ERA5 (RNL).

## Datos

| Fuente | Qué se usa | Licencia | Enlace | ¿Se redistribuye aquí? |
|---|---|---|---|---|
| CHIRPS v2.0 (Funk et al. 2015) | Lluvia mensual y diaria, 0,05° | Dominio público | [doi:10.1038/sdata.2015.66](https://doi.org/10.1038/sdata.2015.66) | Derivado: media anual 2017–2025 y métricas |
| CHIRPS v3.0 (Funk et al. 2026) | Lluvia mensual y diaria (SAT y RNL), 0,05° | Dominio público; el productor también enlaza CC BY 4.0 | [doi:10.15780/G2JQ0P](https://doi.org/10.15780/G2JQ0P), [doi:10.1038/s41597-026-07096-4](https://doi.org/10.1038/s41597-026-07096-4) | Derivado: media anual 2017–2025 y métricas |
| SENAMHI | Series de 5 estaciones recientes y 2 históricas | Términos de SENAMHI, con atribución obligatoria | [Descarga de datos](https://www.senamhi.gob.pe/site/descarga-datos/) | No. Solo promedios mensuales, métricas y factores de corrección |
| SENAMHI | Inventario de estaciones de la cuenca (código, nombre, coordenadas) | Metadatos públicos del mapa de estaciones | [Mapa de estaciones](https://www.senamhi.gob.pe/mapas/mapa-estaciones-2/) | Sí: `datos/referencia/inventario_mantaro.csv` |
| IGP, LAMAR, EMA del Observatorio de Huancayo | Lluvia horaria 2018–2025 | Open Data Commons Attribution (ODC-By) | [datosabiertos.gob.pe](https://www.datosabiertos.gob.pe/dataset/estaci%C3%B3n-meteorol%C3%B3gica-autom%C3%A1tica-para-variables-atmosf%C3%A9ricas-de-lamar-jun%C3%ADn-per%C3%BA-instituto) | Sí: `igp_horaria.csv` |
| PISCOp v3 (Gutierrez y Lavado-Casimiro 2026) | Referencia interpolada de estaciones, mensual | GPL 3.0+ | [doi:10.6084/m9.figshare.32411886.v1](https://doi.org/10.6084/m9.figshare.32411886.v1) | Derivado: media anual 2017–2025 |
| ANA | Cuenca 4996 y red de ríos | Servicio público sin licencia publicada | [IDEP, ANA_WMS](https://www.idep.gob.pe/geoportal/rest/services/INSTITUCIONALES/ANA_WMS/FeatureServer) | No: se descarga con `descargar_arcgis.py` |
| Copernicus DEM GLO-30 | Relieve del mapa | Licencia Copernicus DEM, uso libre con atribución | [Copernicus DEM](https://spacedata.copernicus.eu/collections/copernicus-digital-elevation-model) | No: se descarga con `descargar_y_recortar_dem.py` |
| Natural Earth 1:50m, Admin 0 | Contorno del Perú del mapa de ubicación de los exploradores | Dominio público | [naturalearthdata.com](https://www.naturalearthdata.com/downloads/50m-cultural-vectors/) | Sí, simplificado dentro del HTML |

`datos/FUENTES.json` lista cada archivo descargado el 2026-10-28 con su URL, tamaño, SHA-256, licencia y cita.

**Series de SENAMHI.** Las series de estaciones no se redistribuyen. Se obtienen en el portal de [descarga de datos de SENAMHI](https://www.senamhi.gob.pe/site/descarga-datos/), estación por estación, con los códigos de `datos/procesados/estaciones.csv` (Huayao 112056, Jauja 111005, La Oroya 111046, Cerro de Pasco 110037 y Marcapomacocha 472D9030); las series históricas de Jauja y Huayao (códigos 000503 y 000635) requieren registro en el portal. Toda publicación con estos datos lleva la frase: «Información recopilada y trabajada por el Servicio Nacional de Meteorología e Hidrología del Perú. El uso que se le da a esta información es de mi (nuestra) entera responsabilidad.»

**Concordancia con estaciones.** CHIRPS incorpora estaciones, probablemente algunas de SENAMHI, así que la comparación mide concordancia. Antes de comparar se aplicó control de calidad a las series recientes (Cerro de Pasco 2019–2022 queda en revisión) y la estación del IGP sirve como contraste instrumental.

## Reproducir

Requisitos: [uv](https://docs.astral.sh/uv/) (Python 3.10 o más) y unos 900 MB libres para los datos crudos. Las figuras usan IBM Plex Sans y JetBrains Mono si están instaladas; sin ellas, matplotlib usa su fuente por defecto.

1. Clonar y preparar el entorno:

   ```bash
   git clone https://github.com/mytnatureint/caso-lluvia-mantaro.git
   cd caso-lluvia-mantaro
   uv sync
   ```

2. Figuras desde los datos incluidos (fig3, fig4, fig5, fig6 y fig9):

   ```bash
   uv run python scripts/figuras/figuras.py datos salidas/figuras
   ```

3. Datos crudos, en `datos/crudos/`:

   ```bash
   uv run python scripts/descarga/descargar_arcgis.py           # cuenca, ríos y estaciones de la ANA
   uv run python scripts/descarga/descargar_y_recortar_dem.py   # relieve Copernicus GLO-30
   for m in mensual diario v3_mensual v3_sat v3_rnl; do
     uv run python scripts/descarga/descargar_chirps_cog.py datos/crudos $m   # CHIRPS recortado al Mantaro
   done
   uv run python scripts/descarga/descargar_pisco.py            # PISCOp v3 mensual
   uv run python scripts/descarga/descargar_igp.py              # IGP-LAMAR
   mkdir -p datos/crudos/senamhi && cp datos/referencia/inventario_mantaro.csv datos/crudos/senamhi/
   ```

   Las series de SENAMHI van en `datos/crudos/senamhi/series_recientes/` (tablas `<código>_*_tabla.csv` y descargas mensuales) y `datos/crudos/senamhi/series_historicas/` (`qc*.txt`).

4. Pipeline, con las series de SENAMHI en su sitio:

   ```bash
   for p in p1_series p2_control_calidad p3_igp p4_comparacion p5_pixeles p6_correccion; do
     uv run python scripts/pipeline/$p.py datos/crudos datos/procesados
   done
   uv run python scripts/pipeline/test_p4_comparacion.py datos/crudos datos/procesados salidas/prueba_p4
   ```

   Cada paso deja un JSON de control (`p1_series.json` … `p6_correccion.json`) con los conteos y las reglas aplicadas.

5. Todas las figuras, incluido el mapa (fig1), con los crudos y las series:

   ```bash
   uv run python scripts/figuras/figuras.py datos salidas/figuras
   ```

6. Explorador:

   ```bash
   uv run python scripts/pipeline/p7_preparar_app.py datos/crudos datos/procesados datos/procesados/cifras.json exploradores/explorador/fuente/datos.json
   uv run python scripts/ensamblar_explorador.py exploradores/explorador/fuente/plantilla.html exploradores/explorador/fuente/datos.json exploradores/explorador/index.html
   ```

## Estructura

```
caso-lluvia-mantaro/
├── datos/
│   ├── procesados/        métricas, climatologías, factores, controles por paso y medias anuales (NetCDF)
│   ├── referencia/        inventario de estaciones de SENAMHI en la cuenca
│   └── FUENTES.json       archivos de origen con URL, SHA-256 y licencia
├── scripts/
│   ├── descarga/          descarga de CHIRPS, PISCOp, IGP, ANA y relieve
│   ├── pipeline/          p1 a p6 (series, control de calidad, IGP, comparación, píxeles, corrección) y p7 (datos del explorador)
│   ├── figuras/           figuras.py
│   └── ensamblar_explorador.py
├── figuras/               figuras publicadas en la página del caso
├── exploradores/explorador/   index.html (un solo archivo) y fuente/ (plantilla y datos)
├── pyproject.toml, uv.lock
├── CITATION.cff
└── LICENSE
```

## Exploradores

`exploradores/explorador/index.html` es un solo archivo con los datos incrustados (promedios y métricas, sin series de SENAMHI). Se abre con doble clic o desde cualquier hosting estático. Tiene cinco pestañas: mapa de la lluvia anual de CHIRPS v2 o v3 con sus píxeles, ciclo anual por estación, tablero de métricas, corrección con estaciones, y método y fuentes. Carga IBM Plex Sans y JetBrains Mono desde Google Fonts. Dentro de la página del caso toma el tema claro u oscuro del sitio. Un mapa pequeño del Perú marca la cuenca; se oculta en pantallas de menos de 520 px. Con `?lang=en` al final de la dirección (por ejemplo `index.html?lang=en`) se muestran en inglés; `scripts/pruebas/prueba_ingles.py` comprueba que no queden textos en español.

## Cómo citar

Moya, D. y Tapia, F. (2026). *Lluvia satelital frente a estaciones en la cuenca del Mantaro, 2017–2025* (versión 1.0.0). M&T Nature Intelligence SAC. https://github.com/mytnatureint/caso-lluvia-mantaro

Los metadatos están en `CITATION.cff`. Cita también las fuentes de datos de la tabla anterior.

## Licencia

El código se publica con licencia MIT (`LICENSE`), © 2026 M&T Nature Intelligence SAC. Figuras y textos: CC BY 4.0. Los datos conservan la licencia de su fuente.
