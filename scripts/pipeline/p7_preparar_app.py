"""Datos de la app interactiva del caso 3 (solo agregados ya publicados y capas de dominio público).

Uso: python -I preparar_app.py <datos/crudos> <datos/procesados> <cifras.json> <salida.json>
"""
import json
import sys
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import xarray as xr
from shapely import contains_xy

C, P, CIF, OUT = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4])
cif = json.loads(CIF.read_text())
p4 = json.loads((P / "p4_comparacion.json").read_text())
REC = ["472D9030", "110037", "111046", "111005", "112056"]
HIST10 = ["155121", "155115", "156126", "000625", "000659", "155231", "000657", "000477", "000608", "006200"]

cu = gpd.read_file(C / "ana_hidrografia/mantaro_ana_paginado.geojson").to_crs(4326)
geom = cu.union_all().simplify(0.004)
rios = gpd.read_file(C / "ana_hidrografia/rios_ana_4996_paginado.geojson").to_crs(4326)


def coords(g):
    gs = getattr(g, "geoms", [g])
    out = []
    for x in gs:
        ring = x.exterior.coords if hasattr(x, "exterior") else x.coords
        out.append([[round(a, 4), round(b, 4)] for a, b in ring])
    return out


cuenca = coords(geom)
rlist = []
for g in rios.geometry:
    rlist += coords(g.simplify(0.006))

grillas = {}
for prod in ["CHIRPS v2", "CHIRPS v3"]:
    a = xr.open_dataarray(P / p4["capas_mapa"][prod]["archivo"])
    if a.latitude.values[0] < a.latitude.values[-1]:
        a = a.isel(latitude=slice(None, None, -1))
    lon, lat = a.longitude.values, a.latitude.values
    LO, LA = np.meshgrid(lon, lat)
    dentro = contains_xy(cu.union_all(), LO, LA)
    v = np.where(dentro & np.isfinite(a.values), np.round(a.values), -1).astype(int)
    grillas[prod] = {"lon0": round(float(lon[0]), 5), "lat0": round(float(lat[0]), 5),
                     "d": round(float(abs(lon[1] - lon[0])), 5), "nx": len(lon), "ny": len(lat),
                     "v": v.ravel().tolist()}

est = pd.read_csv(P / "estaciones.csv", dtype={"id": str}).set_index("id")
inv = pd.read_csv(C / "senamhi/inventario_mantaro.csv", dtype=str)
hist = inv[inv.codigo_ficha.isin(HIST10)].drop_duplicates("codigo_ficha")
historicas = [{"nombre": n.title(), "lat": float(y), "lon": float(x)} for n, y, x in zip(hist.nombre, hist.latitud, hist.longitud)]

clim = pd.read_csv(P / "climatologia_productos.csv", dtype={"id": str})
clim = clim[clim.periodo == "2017–2025"]
estaciones = []
for c in REC:
    e = cif["estaciones"][c]
    k3 = clim[(clim.id == c) & (clim.producto == "CHIRPS v3")].sort_values("mes")
    estaciones.append({
        "id": c, "nombre": e["nombre"], "lat": e["lat"], "lon": e["lon"], "alt": e["alt"],
        "nota": "Años 2019–2022 en revisión; se comparan los meses aceptados." if c == "110037" else "",
        "meses": e["meses_validos"],
        "clim": {"Estación": e["clim_est"], "CHIRPS v2": e["clim_chirps"],
                 "CHIRPS v3": k3.producto_mm.round(1).tolist(), "PISCOp v3": e["clim_pisco"]},
        "anual": {"Estación": e["anual_est_mm"], "CHIRPS v2": e["anual_chirps_mm"], "CHIRPS v3": e["anual_v3_mm"]},
        "mensual": {"CHIRPS v2": {"kge": e["kge_chirps"], "sesgo": e["pbias_chirps_pct"], "r": e["r_chirps"]},
                    "CHIRPS v3": {"kge": e["kge_v3"], "sesgo": e["pbias_v3_pct"], "r": e["r_v3"]}},
        "diario": {k: {"pod": e[f"pod_{s}"], "far": e[f"far_{s}"], "csi": e[f"csi_{s}"], "r": e[f"r_dia_{s}"]}
                   for k, s in [("CHIRPS v2", "v2"), ("CHIRPS v3 SAT", "v3_sat"), ("CHIRPS v3 RNL", "v3_rnl")]},
    })
igp = {"nombre": "IGP Huancayo", "lat": float(est.lat["IGP"]), "lon": float(est.lon["IGP"])}

R = pd.read_csv(P / "correccion_resumen.csv")
R = R[R.producto.isin(["CHIRPS v2", "CHIRPS v3"])]
correccion = [{"escenario": r.escenario, "producto": r.producto, "metodo": r.metodo, "n": int(r.estaciones),
               "kge": round(r.kge_mediana, 3), "sesgo": round(r.abs_pbias_medio, 1)} for r in R.itertuples()]
px = {k: {"pixeles": v["pixeles_en_cuenca"], "km": v["tamano_pixel_km"][0], "frac1200": round(v["frac_cuenca_mas_de_1200"], 3),
          "media": round(v["media_cuenca_mm"]), "max": round(v["max_cuenca_mm"])}
      for k, v in json.loads((P / "p5_pixeles.json").read_text())["producto"].items() if k.startswith("CHIRPS")}

d = {"cuenca": cuenca, "rios": rlist, "grillas": grillas, "estaciones": estaciones, "historicas": historicas,
     "igp": igp, "correccion": correccion, "pixeles": px}
OUT.write_text(json.dumps(d, ensure_ascii=False, separators=(",", ":")))
print(OUT.stat().st_size, "bytes;", {k: len(json.dumps(v)) for k, v in d.items()})
