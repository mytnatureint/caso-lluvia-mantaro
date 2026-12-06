"""Paso 5 · Píxeles de cada producto en la cuenca y su relación con las estaciones.

Para cada capa anual de p4 (`*_anual_2017_2025.nc`):
- píxeles cuyo centro cae en la cuenca ANA 4996 y tamaño del píxel en km (en la latitud media);
- píxeles con al menos una estación SENAMHI (15: 5 recientes y 10 solo históricas);
- fracción de la cuenca (por píxeles) con más de 1 200 mm al año y si alguna estación cae en ella;
- lluvia del producto en el píxel de cada estación.

Uso: python -I p5_pixeles.py <datos/crudos> <datos/procesados>
"""
import json
import sys
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import xarray as xr
from shapely import contains_xy

C, P = Path(sys.argv[1]), Path(sys.argv[2])
UMBRAL = 1200
HIST10 = ["155121", "155115", "156126", "000625", "000659", "155231", "000657", "000477", "000608", "006200"]
REC = ["472D9030", "110037", "111046", "111005", "112056"]

cu = gpd.read_file(C / "ana_hidrografia/mantaro_ana_paginado.geojson").to_crs(4326).union_all()
inv = pd.read_csv(C / "senamhi/inventario_mantaro.csv", dtype=str)
est = pd.concat([inv[inv.codigo_ficha.isin(HIST10)].drop_duplicates("codigo_ficha"), inv[inv.codigo.isin(REC)]])
est = est.assign(lat=est.latitud.astype(float), lon=est.longitud.astype(float))
ctl = {"producto": {}}
p4 = json.loads((P / "p4_comparacion.json").read_text())
for prod, capa in p4["capas_mapa"].items():
    a = xr.open_dataarray(P / capa["archivo"])
    lon, lat = a.longitude.values, a.latitude.values
    LO, LA = np.meshgrid(lon, lat)
    dentro = contains_xy(cu, LO, LA)
    d = float(abs(lon[1] - lon[0]))
    v = a.values
    # píxel de cada estación (más cercano)
    ij = [(int(np.abs(lat - y).argmin()), int(np.abs(lon - x).argmin())) for y, x in zip(est.lat, est.lon)]
    con_est = set(ij)
    vals = {n.title(): float(v[i, j]) for n, (i, j) in zip(est.nombre, ij)}
    mojado = dentro & (v > UMBRAL)
    km = d * 111.32
    ctl["producto"][prod] = {
        "tamano_pixel_grados": d, "tamano_pixel_km": [round(km * np.cos(np.deg2rad(float(lat.mean()))), 1), round(km, 1)],
        "pixeles_en_cuenca": int(dentro.sum()), "pixeles_con_estacion": len(con_est),
        "frac_pixeles_con_estacion": len(con_est) / int(dentro.sum()),
        "frac_cuenca_mas_de_1200": float(mojado.sum() / dentro.sum()),
        "estaciones_en_pixeles_de_mas_de_1200": int(sum(mojado[i, j] for i, j in ij)),
        "max_en_pixel_con_estacion": max(vals.values()), "estacion_max": max(vals, key=vals.get),
        "media_cuenca_mm": float(np.nanmean(v[dentro])), "max_cuenca_mm": float(np.nanmax(v[dentro])),
        "lluvia_en_pixel_de_estacion": vals}
(P / "p5_pixeles.json").write_text(json.dumps(ctl, ensure_ascii=False, indent=1))
print(json.dumps({k: {kk: vv for kk, vv in x.items() if kk != "lluvia_en_pixel_de_estacion"} for k, x in ctl["producto"].items()}, ensure_ascii=False, indent=1))
