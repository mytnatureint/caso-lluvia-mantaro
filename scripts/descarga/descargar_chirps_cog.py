"""Descarga CHIRPS v2.0 recortado al Mantaro leyendo solo la ventana necesaria de cada COG.

Fuente: https://data.chc.ucsb.edu/products/CHIRPS/v2.0/ (Climate Hazards Center, UCSB), sin cuenta.
- Mensual: global_monthly/cogs/chirps-v2.0.AAAA.MM.cog, toda la serie disponible desde 1981.
- Diario: global_daily/cogs/p05/AAAA/chirps-v2.0.AAAA.MM.DD.cog, 2001-01-01 a 2025-12-31.
Recorte: rectángulo de la cuenca ANA 4996 más 0,25° por lado; grilla nativa 0,05°, sin remuestrear.
Lectura por ventana HTTP (GDAL /vsicurl/): no se baja ningún archivo global.
Licencia: dominio público. Cita: Funk et al. 2015, Scientific Data 2, 150066, doi:10.1038/sdata.2015.66.

v3.0 (Funk et al. 2026, CHIRPS3): monthly/global/cogs/chirps-v3.0.AAAA.MM.cog y daily/final/{sat,rnl}/AAAA/
chirps-v3.0.{sat,rnl}.AAAA.MM.DD.tif (TIFF por franjas, no COG: se leen solo las filas de la ventana).
Los diarios v3 se bajan solo para 2017–2025, el periodo de las estaciones recientes.

Uso: python -I descargar_chirps_cog.py <datos/crudos> {mensual|diario|v3_mensual|v3_sat|v3_rnl}
Agrega una entrada por archivo a crudos/MANIFIESTO.json, sin tocar las existentes.
"""
import datetime as dt
import hashlib
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd
import rasterio
import xarray as xr
from rasterio.windows import from_bounds

C, MODO = Path(sys.argv[1]), sys.argv[2]
UA = "myt-casos/1.0"
os.environ.update({"GDAL_HTTP_USERAGENT": UA, "GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR",
                   "CPL_VSIL_CURL_ALLOWED_EXTENSIONS": ".cog,.tif", "GDAL_HTTP_MAX_RETRY": "4", "GDAL_HTTP_RETRY_DELAY": "2"})
BASE = "https://data.chc.ucsb.edu/products/CHIRPS/v2.0"
CITA_CORTA = "Funk et al. 2015, Scientific Data 2, 150066, doi:10.1038/sdata.2015.66"
CITA = "Funk, C. et al. (2015). The climate hazards infrared precipitation with stations, a new environmental record for monitoring extremes. Scientific Data 2, 150066. doi:10.1038/sdata.2015.66"
V3 = MODO.startswith("v3")
if V3:
    BASE = "https://data.chc.ucsb.edu/products/CHIRPS/v3.0"
    CITA_CORTA = "Funk et al. 2026, CHIRPS v3, Scientific Data, doi:10.1038/s41597-026-07096-4"
    CITA = "Funk, C. et al. (2026). The Climate Hazards Center Infrared Precipitation with Stations, version 3. Scientific Data. doi:10.1038/s41597-026-07096-4"
OUT = C / "productos" / ("chirps_v3" if MODO == "v3_mensual" else "chirps_v3_" + MODO[3:] if V3 else "chirps_v2")
OUT.mkdir(parents=True, exist_ok=True)


def puntos(c):
    if isinstance(c[0], (int, float)):
        yield c[:2]
    else:
        for x in c:
            yield from puntos(x)


cu = json.loads((C / "ana_hidrografia/mantaro_ana_paginado.geojson").read_text())
xy = np.array([p for f in cu["features"] for p in puntos(f["geometry"]["coordinates"])])
(X0, Y0), (X1, Y1) = xy.min(0) - 0.25, xy.max(0) + 0.25

if MODO == "mensual":
    fechas = pd.date_range("1981-01-01", dt.date.today(), freq="MS")
    url = lambda t: f"{BASE}/global_monthly/cogs/chirps-v2.0.{t:%Y.%m}.cog"
    nombre, unidad = "chirps_v2_mensual_{}_{}_mantaro.nc", "mm/month"
elif MODO == "v3_mensual":
    fechas = pd.date_range("1981-01-01", dt.date.today(), freq="MS")
    url = lambda t: f"{BASE}/monthly/global/cogs/chirps-v3.0.{t:%Y.%m}.cog"
    nombre, unidad = "chirps_v3_mensual_{}_{}_mantaro.nc", "mm/month"
elif V3:
    v = MODO[3:]
    fechas = pd.date_range("2017-01-01", "2025-12-31", freq="D")
    url = lambda t: f"{BASE}/daily/final/{v}/{t:%Y}/chirps-v3.0.{v}.{t:%Y.%m.%d}.tif"
    nombre, unidad = "chirps_v3_" + v + "_diario_{}_{}_mantaro.nc", "mm/day"
else:
    fechas = pd.date_range("2001-01-01", "2025-12-31", freq="D")
    url = lambda t: f"{BASE}/global_daily/cogs/p05/{t:%Y}/chirps-v2.0.{t:%Y.%m.%d}.cog"
    nombre, unidad = "chirps_v2_diario_{}_{}_mantaro.nc", "mm/day"


def leer(t):
    try:
        with rasterio.open(f"/vsicurl/{url(t)}") as s:
            w = from_bounds(X0, Y0, X1, Y1, s.transform).round_offsets().round_lengths()
            a = s.read(1, window=w).astype("float32")
            nd = s.nodata
            tr = s.window_transform(w)
        if nd is not None:
            a[a == nd] = np.nan
        a[a < 0] = np.nan  # -9999 en el océano
        return t, a, tr
    except rasterio.errors.RasterioIOError:
        return t, None, None


with ThreadPoolExecutor(12) as ex:
    res = list(ex.map(leer, fechas))
ok = [r for r in res if r[1] is not None]
faltan = [str(r[0].date()) for r in res if r[1] is None]
if MODO in ("mensual", "v3_mensual"):  # al final de la serie, los meses aún no publicados se descartan
    ultimo = max(r[0] for r in ok)
    faltan = [f for f in faltan if pd.Timestamp(f) < ultimo]
formas = {r[1].shape for r in ok}
assert len(formas) == 1, f"ventanas de distinto tamaño: {formas}"
tr = ok[0][2]
ny, nx = ok[0][1].shape
lon = tr.c + tr.a * (np.arange(nx) + 0.5)
lat = tr.f + tr.e * (np.arange(ny) + 0.5)
t = pd.DatetimeIndex([r[0] for r in ok])
da = xr.DataArray(np.stack([r[1] for r in ok]), coords={"time": t, "latitude": lat, "longitude": lon},
                  dims=("time", "latitude", "longitude"), name="precip",
                  attrs={"units": unidad, "long_name": "Climate Hazards Center InfraRed Precipitation with Station data, " + ("v3.0" if V3 else "v2.0")})
ds = da.to_dataset()
ds.attrs = {"source": f"{BASE} (COG, lectura por ventana)", "license": "Public domain (copyright waived)",
            "citation": CITA_CORTA,
            "recorte": f"lon {X0:.3f}..{X1:.3f}, lat {Y0:.3f}..{Y1:.3f}; grilla nativa 0,05°",
            "fecha_descarga": dt.datetime.now(dt.timezone.utc).isoformat(), "fechas_sin_archivo": ",".join(faltan)}
f = OUT / nombre.format(t.min().year, t.max().year)
ds.to_netcdf(f, encoding={"precip": {"zlib": True, "complevel": 4}})

URL_PATRON = url(pd.Timestamp("2000-01-31")).replace(BASE + "/", "").replace("2000", "AAAA").replace(".01.31", ".MM.DD" if "dia" in nombre else ".MM").replace(".01.", ".MM.")
# Manifiesto: agrega o reemplaza solo la entrada de este archivo
man_p = C / "MANIFIESTO.json"
man = json.loads(man_p.read_text())
ruta = str(f.relative_to(C))
man = [m for m in man if m.get("ruta") != ruta]
man.append({"ruta": ruta, "url_o_asset": f"{BASE}/{URL_PATRON} (ventana leída por HTTP, recorte local)",
            "fecha_descarga": ds.attrs["fecha_descarga"], "sha256": hashlib.sha256(f.read_bytes()).hexdigest(), "bytes": f.stat().st_size,
            "licencia": "Dominio público (CHIRPS, CHC-UCSB)" if V3 else "Dominio público (CHIRPS, derechos renunciados por Pete Peterson, CHC-UCSB)",
            "cita_sugerida": CITA})
man_p.write_text(json.dumps(man, ensure_ascii=False, indent=1))
print(json.dumps({"archivo": ruta, "pasos": len(t), "desde": str(t.min().date()), "hasta": str(t.max().date()),
                  "grilla": [ny, nx], "faltan": faltan[:20], "n_faltan": len(faltan), "bytes": f.stat().st_size}, ensure_ascii=False))
