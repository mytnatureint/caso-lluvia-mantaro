"""Paso 4 · Concordancia entre productos de lluvia en grilla y las estaciones.

Productos:
- PISCOp v3 mensual (`crudos/pisco/PISCOp_m.nc`), siempre.
- Todo NetCDF en `crudos/productos/<producto>/` (prompt `caso3_complemento_productos_sin_cuenta.md`):
  CHIRPS v2/v3, PERSIANN-CDR, TerraClimate, PISCOp diario, y cuando haya cuenta, IMERG y ERA5-Land.
  La variable es la única de tres dimensiones con tiempo; la frecuencia se deduce del paso de tiempo.
  Unidades aceptadas: diario en mm o mm/día; mensual en mm o mm/mes, o mm/día (× días del mes).
  Otra unidad detiene ese producto y queda anotada en el control.

Reglas:
- Píxel más cercano a la estación, sin interpolar.
- Estaciones: meses y días «en revisión» del paso 2 fuera. El IGP no es referencia (contraste
  instrumental en revisión, DECISIONES 2026-10-28).
- Períodos: 2001-2014 con las series históricas y 2017-2025 con las recientes.
- Mensual desde diario: solo meses completos en el producto.
- Métricas en los meses (o días) con dato en los dos lados: n, r de Pearson, sesgo porcentual
  100·(Σsim − Σobs)/Σobs y KGE (Gupta et al. 2009) con sus componentes α = σsim/σobs y β = μsim/μobs.
  Mínimo 24 meses o 365 días; con menos, la fila queda con n y sin métricas.
- Detección diaria con umbral de 1 mm (Cerro de Pasco casi no registra lluvias menores, paso 2):
  POD = aciertos/(aciertos+fallos), FAR = falsas alarmas/(aciertos+falsas alarmas), CSI.
- «Concordancia», no «validación»: varios productos incorporan estaciones SENAMHI.

Uso: python -I p4_comparacion.py <datos/crudos> <datos/procesados> [<carpeta_productos>]
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr

PERIODOS = {"2001–2014": ("2001-01-01", "2014-12-31", "historica"),
            "2017–2025": ("2017-01-01", "2025-12-31", "reciente")}
NOMBRES = {"chirps_v2": "CHIRPS v2", "chirps_v3_rnl": "CHIRPS v3 RNL", "chirps_v3_sat": "CHIRPS v3 SAT",
           "chirps_v3": "CHIRPS v3", "persiann_cdr": "PERSIANN-CDR", "terraclimate": "TerraClimate",
           "pisco_diario": "PISCOp v3 diario", "piscop_d": "PISCOp v3 diario", "imerg": "IMERG Final", "era5_land": "ERA5-Land"}
ESPERADOS = ["CHIRPS v2", "CHIRPS v2 diario", "CHIRPS v3 RNL", "CHIRPS v3 SAT", "PERSIANN-CDR", "TerraClimate", "PISCOp v3 diario",
             "IMERG Final", "ERA5-Land"]
UMBRAL_DIA, MIN_MESES, MIN_DIAS = 1.0, 24, 365


# ---------- métricas ----------
def metricas(obs, sim, minimo):
    j = pd.concat({"o": obs, "s": sim}, axis=1).dropna()
    out = {"n": len(j)}
    if len(j) < minimo or j.o.sum() == 0:
        return out
    r = float(np.corrcoef(j.o, j.s)[0, 1])
    alfa = float(j.s.std() / j.o.std())
    beta = float(j.s.mean() / j.o.mean())
    out.update({"r": r, "pbias_pct": float(100 * (j.s.sum() - j.o.sum()) / j.o.sum()), "alfa": alfa, "beta": beta,
                "kge": float(1 - np.sqrt((r - 1) ** 2 + (alfa - 1) ** 2 + (beta - 1) ** 2))})
    return out


def deteccion(obs, sim, umbral=UMBRAL_DIA):
    j = pd.concat({"o": obs, "s": sim}, axis=1).dropna()
    if len(j) < MIN_DIAS:
        return {}
    o, s = j.o >= umbral, j.s >= umbral
    a, f, fa = int((o & s).sum()), int((o & ~s).sum()), int((~o & s).sum())
    return {"pod": a / (a + f) if a + f else np.nan, "far": fa / (a + fa) if a + fa else np.nan,
            "csi": a / (a + f + fa) if a + f + fa else np.nan}


# ---------- lectura de productos ----------
def _coord(ds, opciones):
    for c in opciones:
        if c in ds.coords or c in ds.dims:
            return c
    raise ValueError(f"sin coordenada {opciones}")


def leer_pisco_mensual(C):
    pm = xr.open_dataset(C / "pisco/PISCOp_m.nc", decode_times=False)["precipitation"]
    pm = pm.assign_coords(Z1=pd.date_range("1981-01-01", periods=pm.sizes["Z1"], freq="MS")).rename(Z1="time")
    return {"PISCOp v3": {"da": pm, "frecuencia": "mensual", "factor_dia": False, "archivos": ["pisco/PISCOp_m.nc"],
                          "unidad": pm.attrs.get("units", "mm/mes (readme v3)")}}


DIA_OK = {"mm", "mm/day", "mm/d", "mmd-1", "mmday-1", "kgm-2", "kgm-2d-1", "mm/dia"}
MES_OK = {"mm", "mm/month", "mm/mes", "mmmonth-1"}


def _abrir(f):
    """Abre un NetCDF de producto y devuelve (DataArray, frecuencia, unidad, factor_dia)."""
    ds = xr.open_dataset(f)
    tdim = _coord(ds, ["time", "T", "Z1"])
    vs = [v for v in ds.data_vars if ds[v].ndim == 3 and tdim in ds[v].dims]
    if len(vs) != 1:
        raise ValueError(f"{f.name}: variables candidatas {vs}")
    ren = {tdim: "time", _coord(ds, ["lat", "latitude", "y"]): "latitude", _coord(ds, ["lon", "longitude", "x"]): "longitude"}
    da = ds[vs[0]].rename({k: v for k, v in ren.items() if k != v})
    paso = float(np.median(np.diff(da.time.values).astype("timedelta64[h]").astype(float))) / 24
    frec = "diario" if paso < 2 else "mensual" if 27 <= paso <= 32 else None
    if frec is None:
        raise ValueError(f"{f.name}: paso de tiempo de {paso:.1f} días")
    u = str(da.attrs.get("units", "")).lower().replace(" ", "")
    if frec == "diario" and u not in DIA_OK:
        raise ValueError(f"{f.name}: unidad diaria no reconocida «{u}»")
    factor_dia = frec == "mensual" and u in {"mm/day", "mm/d", "mmd-1", "mmday-1"}
    if frec == "mensual" and u not in MES_OK and not factor_dia:
        raise ValueError(f"{f.name}: unidad mensual no reconocida «{u}»")
    return da, frec, u, factor_dia


def leer_productos(carpeta, control):
    """Un producto por carpeta y frecuencia. Si una carpeta trae mensual y diario, el diario se
    llama «<producto> diario». Los archivos de una misma frecuencia se unen en serie_en."""
    prods = {}
    if not carpeta.exists():
        return prods
    for d in sorted(p for p in carpeta.iterdir() if p.is_dir()):
        base = NOMBRES.get(d.name.lower(), d.name)
        grupos = {}
        for f in sorted(d.glob("*.nc")):
            try:
                da, frec, u, fd = _abrir(f)
                grupos.setdefault(frec, []).append((f, da, u, fd))
            except Exception as e:  # el archivo queda fuera y se anota
                control["productos_con_error"][f"{base} · {f.name}"] = str(e)
        for frec, xs in grupos.items():
            nombre = base + (" diario" if frec == "diario" and len(grupos) > 1 else "")
            prods[nombre] = {"da": xs[0][1], "partes": [x[1] for x in xs], "frecuencia": frec, "factor_dia": xs[0][3],
                             "unidad": xs[0][2], "archivos": [str(x[0].relative_to(carpeta.parent)) for x in xs]}
    return prods


def serie_en(p, lat, lon):
    partes = []
    for da in p.get("partes", [p["da"]]):
        x = da.sel(latitude=lat, longitude=lon, method="nearest")
        partes.append(pd.Series(x.values, index=pd.DatetimeIndex(x.time.values).normalize()))
    s = pd.concat(partes).sort_index()
    s = s[~s.index.duplicated()]
    if p["frecuencia"] == "mensual":
        s.index = s.index.to_period("M").to_timestamp()
        if p["factor_dia"]:
            s = s * s.index.days_in_month
    return s.astype(float)


def a_mensual(s):
    g = s.resample("MS")
    return g.sum(min_count=1).where(g.count() == g.size().index.days_in_month)


# ---------- ejecución ----------
def ejecutar(C, P, carpeta_prod, salida):
    salida.mkdir(parents=True, exist_ok=True)
    control = {"productos_con_error": {}}
    est = pd.read_csv(P / "estaciones.csv", dtype={"id": str}).set_index("id")
    M = pd.read_csv(P / "lluvia_mensual_cc.csv", parse_dates=["mes"], dtype={"id": str})
    M.loc[M.en_revision, "pp_mm"] = np.nan
    M = M.pivot(index="mes", columns="id", values="pp_mm")
    D = pd.read_csv(P / "lluvia_diaria_cc.csv", parse_dates=["fecha"], dtype={"id": str})
    D.loc[D.en_revision, "pp_mm"] = np.nan
    D = D.pivot(index="fecha", columns="id", values="pp_mm")
    prods = {**leer_pisco_mensual(C), **leer_productos(carpeta_prod, control)}

    filas, clim = [], []
    for pn, p in prods.items():
        for per, (t0, t1, tipo) in PERIODOS.items():
            ids = [i for i in est.index if est.serie[i].startswith(tipo)]
            for i in ids:
                sim = serie_en(p, est.lat[i], est.lon[i])
                obs_m = M[i].loc[t0:t1] if i in M else pd.Series(dtype=float)
                sim_m = (a_mensual(sim) if p["frecuencia"] == "diario" else sim).loc[t0:t1]
                f = {"producto": pn, "periodo": per, "id": i, "nombre": est.nombre[i], "alt": est.alt[i]}
                filas.append({**f, "escala": "mensual", **metricas(obs_m, sim_m, MIN_MESES)})
                if p["frecuencia"] == "diario":
                    obs_d, sim_d = D[i].loc[t0:t1], sim.loc[t0:t1]
                    filas.append({**f, "escala": "diaria", **metricas(obs_d, sim_d, MIN_DIAS), **deteccion(obs_d, sim_d)})
                # climatología en los mismos meses de los dos lados
                j = pd.concat({"estacion": obs_m, pn: sim_m}, axis=1).dropna()
                if len(j) >= MIN_MESES:
                    c = j.groupby(j.index.month).mean()
                    for mes in range(1, 13):
                        clim.append({"periodo": per, "id": i, "producto": pn, "mes": mes,
                                     "estacion_mm": c.estacion.get(mes, np.nan), "producto_mm": c[pn].get(mes, np.nan)})
    T = pd.DataFrame(filas)
    cols = ["producto", "escala", "periodo", "id", "nombre", "alt", "n", "r", "pbias_pct", "kge", "alfa", "beta", "pod", "far", "csi"]
    T = T.reindex(columns=cols)
    T.to_csv(salida / "metricas_productos.csv", index=False, float_format="%.4f")
    pd.DataFrame(clim).to_csv(salida / "climatologia_productos.csv", index=False, float_format="%.3f")
    control.update({
        "productos_leidos": {k: {kk: v[kk] for kk in ("frecuencia", "unidad", "archivos")} for k, v in prods.items()},
        "productos_pendientes": [e for e in ESPERADOS if e not in prods],
        "carpeta_productos": str(carpeta_prod), "filas_con_metricas": int(T.kge.notna().sum()), "filas": len(T)})
    # Contraste: PISCOp frente a las estaciones con meses en revisión, incluyéndolos (sin control de calidad)
    Mr = pd.read_csv(P / "lluvia_mensual_cc.csv", parse_dates=["mes"], dtype={"id": str})
    sin_cc = {}
    for i in sorted(Mr.loc[Mr.en_revision, "id"].unique()):
        o = Mr[Mr.id == i].set_index("mes").pp_mm.loc["2017-01-01":"2025-12-31"]
        sim = serie_en(prods["PISCOp v3"], est.lat[i], est.lon[i]).loc["2017-01-01":"2025-12-31"]
        sin_cc[i] = metricas(o, sim, MIN_MESES)
    control["piscop_con_meses_en_revision"] = sin_cc
    # ¿Con quién coincide cada producto en el píxel de Huayao e IGP (a 11 m)? Meses válidos en las tres series.
    Mt = pd.read_csv(P / "lluvia_mensual.csv", parse_dates=["mes"], dtype={"id": str}).pivot(index="mes", columns="id", values="pp_mm")
    filas_c, anual_c = [], []
    for pn, p in prods.items():
        sim = serie_en(p, est.lat["IGP"], est.lon["IGP"])
        sim = a_mensual(sim) if p["frecuencia"] == "diario" else sim
        j = pd.concat({"huayao": Mt["112056"], "igp": Mt["IGP"], "producto": sim}, axis=1).dropna().loc["2018":"2025"]
        for per, (a, b) in {"2018–2021": ("2018", "2021"), "2022–2025": ("2022", "2025")}.items():
            x = j.loc[a:b]
            filas_c.append({"producto": pn, "periodo": per, "meses": len(x),
                            "razon_huayao": x.producto.sum() / x.huayao.sum(), "razon_igp": x.producto.sum() / x.igp.sum(),
                            "kge_huayao": metricas(x.huayao, x.producto, 12).get("kge"), "kge_igp": metricas(x.igp, x.producto, 12).get("kge")})
        y = j.groupby(j.index.year).sum()
        for anio, f in y.iterrows():
            anual_c.append({"producto": pn, "anio": anio, "huayao_mm": f.huayao, "igp_mm": f.igp, "producto_mm": f.producto, "meses": int((j.index.year == anio).sum())})
    pd.DataFrame(filas_c).to_csv(salida / "coincidencia_huayao_igp.csv", index=False, float_format="%.4f")
    pd.DataFrame(anual_c).to_csv(salida / "coincidencia_huayao_igp_anual.csv", index=False, float_format="%.2f")
    control["coincidencia_huayao_igp"] = filas_c

    # Capas del mapa: lluvia media anual 2017-2025 de cada producto, recortada al rectángulo de la cuenca
    cu = json.loads((C / "ana_hidrografia/mantaro_ana_paginado.geojson").read_text())
    xy = np.array([pt for f in cu["features"] for pt in _puntos(f["geometry"]["coordinates"])])
    (x0, y0), (x1, y1) = xy.min(0) - 0.2, xy.max(0) + 0.2
    control["capas_mapa"] = {}
    for pn, p in prods.items():
        if p["frecuencia"] != "mensual":
            continue
        da = p["da"]
        if len(p.get("partes", [da])) > 1:
            continue
        pv = da.sel(time=slice("2017-01-01", "2025-12-31"))
        if p["factor_dia"]:
            pv = pv * pv.time.dt.days_in_month
        anual = pv.groupby("time.month").mean("time").sum("month", min_count=12)
        anual = anual.where((anual.longitude >= x0) & (anual.longitude <= x1) & (anual.latitude >= y0) & (anual.latitude <= y1), drop=True)
        arch = ("pisco" if pn == "PISCOp v3" else pn.lower().replace(" ", "_").replace("-", "_")) + "_anual_2017_2025.nc"
        anual.rename("lluvia_media_anual_mm").to_netcdf(salida / arch)
        control["capas_mapa"][pn] = {"archivo": arch, "min_mm": float(anual.min()), "max_mm": float(anual.max())}
    (salida / "p4_comparacion.json").write_text(json.dumps(control, ensure_ascii=False, indent=1))
    return T, control


def _puntos(c):
    if isinstance(c[0], (int, float)):
        yield c[:2]
    else:
        for x in c:
            yield from _puntos(x)


if __name__ == "__main__":
    C, P = Path(sys.argv[1]), Path(sys.argv[2])
    carpeta = Path(sys.argv[3]) if len(sys.argv) > 3 else C / "productos"
    T, ctl = ejecutar(C, P, carpeta, P)
    print(json.dumps(ctl, ensure_ascii=False, indent=1))
    print(T[T.kge.notna()].round(3).to_string(index=False))
