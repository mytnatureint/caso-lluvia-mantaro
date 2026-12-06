"""Prueba del paso 4 con un producto diario sintético (no es un dato publicado).

El producto vale 1,1 × la estación en el píxel de cada estación reciente y 0 en el resto.
Se espera: r = 1, sesgo = +10 %, α = β = 1,1, KGE = 1 − √0,02 ≈ 0,8586, en diario y en mensual.
También comprueba las métricas con casos hechos a mano.

Uso: python -I test_p4_comparacion.py <datos/crudos> <datos/procesados> <carpeta_temporal>
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import xarray as xr  # noqa: E402

import p4_comparacion as p4  # noqa: E402

C, P, TMP = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])

# 1 · métricas a mano
o = pd.Series([0, 2, 4, 6, 8.0] * 10)
m = p4.metricas(o, o * 2, 10)
assert abs(m["r"] - 1) < 1e-12 and abs(m["pbias_pct"] - 100) < 1e-9 and abs(m["kge"] - (1 - np.sqrt(2))) < 1e-9
idx = pd.date_range("2017-01-01", periods=400)
ob = pd.Series(np.tile([0, 2, 0, 3.0], 100), idx)
si = pd.Series(np.tile([0, 2, 1.5, 0.0], 100), idx)
d = p4.deteccion(ob, si)
assert abs(d["pod"] - 0.5) < 1e-12 and abs(d["far"] - 0.5) < 1e-12 and abs(d["csi"] - 1 / 3) < 1e-12

# 2 · producto sintético de extremo a extremo
est = pd.read_csv(P / "estaciones.csv", dtype={"id": str}).set_index("id")
D = pd.read_csv(P / "lluvia_diaria_cc.csv", parse_dates=["fecha"], dtype={"id": str})
D.loc[D.en_revision, "pp_mm"] = np.nan
D = D.pivot(index="fecha", columns="id", values="pp_mm").loc["2017-01-01":"2025-12-31"]
lat = np.round(np.arange(-13.5, -10.0, 0.05), 3)
lon = np.round(np.arange(-77.0, -74.0, 0.05), 3)
v = np.zeros((len(D), len(lat), len(lon)), "float32")
rec = [i for i in est.index if est.serie[i].startswith("reciente")]
for i in rec:
    a, b = np.abs(lat - est.lat[i]).argmin(), np.abs(lon - est.lon[i]).argmin()
    # faltantes = media del mes, igual que el escalado mensual de la estación
    lleno = D[i].fillna(D[i].groupby(D.index.to_period("M")).transform("mean")).fillna(0)
    v[:, a, b] = 1.1 * lleno.values
carpeta = TMP / "productos" / "sintetico"
carpeta.mkdir(parents=True, exist_ok=True)
xr.Dataset({"precip": (("time", "latitude", "longitude"), v, {"units": "mm/day"})},
           coords={"time": D.index.values, "latitude": lat, "longitude": lon}).to_netcdf(carpeta / "sintetico_diario.nc")
T, ctl = p4.ejecutar(C, P, TMP / "productos", TMP / "salida")
assert "sintetico" in ctl["productos_leidos"], ctl
s = T[(T.producto == "sintetico") & (T.periodo == "2017–2025")]
assert len(s) == 2 * len(rec), s
for _, f in s.iterrows():
    assert abs(f.r - 1) < 1e-6 and abs(f.pbias_pct - 10) < 1e-4 and abs(f.kge - (1 - np.sqrt(0.02))) < 1e-4, f
    if f.escala == "diaria":
        assert f.pod == 1.0 and 0 <= f.far < 0.05, f
print(s[["escala", "nombre", "n", "r", "pbias_pct", "kge", "pod", "far"]].round(4).to_string(index=False))
print("prueba del paso 4: ok")
