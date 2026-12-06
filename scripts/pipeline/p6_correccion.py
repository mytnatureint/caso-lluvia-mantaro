"""Paso 6 · Corrección de los productos de lluvia con las estaciones, validada sin hacer trampa.

Método: factor multiplicativo por mes del año, f(m) = Σ estación / Σ producto en los meses con dato en
los dos lados, sumando una ventana de tres meses centrada en m (dic-ene-feb para enero, etc.) para que
los meses secos, con totales cercanos a cero, no den factores extremos. Factor acotado a [0,25; 4].
El producto corregido es producto × f(mes). Corrige el volumen y el ciclo anual; no cambia el ritmo
mes a mes (r) ni la detección diaria.

Escenarios (nunca se evalúa una estación con un factor calculado con sus propios meses de evaluación):
- «Sin estación en el sitio» (validación cruzada dejando una estación fuera, 2017–2025, 5 estaciones):
    red  · factor común calculado con las otras 4 estaciones juntas;
    idw  · factor de cada una de las otras 4, interpolado por distancia inversa al cuadrado (en log).
- «Con estación en el sitio» (validación temporal en la misma estación):
    local_2017_2020 · factor de 2017–2020, evaluado en 2021–2025;
    local_historico · factor de 2001–2014 (series históricas de Jauja y Huayao), evaluado en 2017–2025.
Referencia: crudo, el producto sin corregir en los mismos meses de evaluación.

Uso: python -I p6_correccion.py <datos/crudos> <datos/procesados>
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from p4_comparacion import leer_pisco_mensual, leer_productos, metricas, serie_en, a_mensual  # noqa: E402

C, P = Path(sys.argv[1]), Path(sys.argv[2])
PRODUCTOS = ["CHIRPS v2", "CHIRPS v3", "PISCOp v3"]  # mensuales; los diarios v3 suman lo mismo que v3 mensual
REC = ["472D9030", "110037", "111046", "111005", "112056"]
HIST = {"111005": "H000503", "112056": "H000635"}  # Jauja y Huayao: misma estación, serie histórica
F_MIN, F_MAX, MIN_EVAL = 0.25, 4.0, 24

est = pd.read_csv(P / "estaciones.csv", dtype={"id": str}).set_index("id")
M = pd.read_csv(P / "lluvia_mensual_cc.csv", parse_dates=["mes"], dtype={"id": str})
M.loc[M.en_revision, "pp_mm"] = np.nan
M = M.pivot(index="mes", columns="id", values="pp_mm")
ctl = {"productos_con_error": {}}
prods = {**leer_pisco_mensual(C), **leer_productos(C / "productos", ctl)}
faltan = [p for p in PRODUCTOS if p not in prods]
PRODUCTOS = [p for p in PRODUCTOS if p in prods]


def sat_en(pn, i):
    p = prods[pn]
    s = serie_en(p, est.lat[i], est.lon[i])
    return a_mensual(s) if p["frecuencia"] == "diario" else s


def factores(pares):
    """pares: lista de DataFrames con columnas o (estación) y s (producto). Devuelve f por mes 1..12."""
    j = pd.concat([x.dropna() for x in pares])
    so, ss = j.o.groupby(j.index.month).sum(), j.s.groupby(j.index.month).sum()
    so, ss = so.reindex(range(1, 13), fill_value=0), ss.reindex(range(1, 13), fill_value=0)
    f = {}
    for m in range(1, 13):
        v = [(m - 2) % 12 + 1, m, m % 12 + 1]
        f[m] = float(np.clip(so[v].sum() / ss[v].sum(), F_MIN, F_MAX)) if ss[v].sum() > 0 else 1.0
    return pd.Series(f)


def aplicar(s, f):
    return s * f.reindex(s.index.month).values


def km(i, k):
    dy = (est.lat[i] - est.lat[k]) * 111.32
    dx = (est.lon[i] - est.lon[k]) * 111.32 * np.cos(np.deg2rad(est.lat[i]))
    return float(np.hypot(dx, dy))


filas, fac = [], []
for pn in PRODUCTOS:
    pares = {i: pd.concat({"o": M[i], "s": sat_en(pn, i)}, axis=1).loc["2017":"2025"] for i in REC}
    # factores de cada estación con todos sus meses (para la tabla y el idw)
    f_est = {i: factores([pares[i]]) for i in REC}
    for i in REC:
        for m, v in f_est[i].items():
            fac.append({"producto": pn, "id": i, "nombre": est.nombre[i], "mes": m, "factor": v})
    for i in REC:
        x = pares[i].dropna()
        otras = [k for k in REC if k != i]
        cand = {"crudo": x.s,
                "red": aplicar(x.s, factores([pares[k] for k in otras])),
                "idw": aplicar(x.s, np.exp(sum(np.log(f_est[k]) / km(i, k) ** 2 for k in otras) / sum(1 / km(i, k) ** 2 for k in otras)))}
        for metodo, s in cand.items():
            filas.append({"producto": pn, "escenario": "sin estación (LOO)", "metodo": metodo, "id": i,
                          "nombre": est.nombre[i], "evaluacion": "2017–2025", **metricas(x.o, s, MIN_EVAL)})
        # temporal en la misma estación: 2017–2020 → 2021–2025
        cal, ev = pares[i].loc["2017":"2020"], pares[i].loc["2021":"2025"].dropna()
        if cal.dropna().shape[0] >= 12 and len(ev) >= MIN_EVAL:
            for metodo, s in {"crudo": ev.s, "local_2017_2020": aplicar(ev.s, factores([cal]))}.items():
                filas.append({"producto": pn, "escenario": "con estación (temporal)", "metodo": metodo, "id": i,
                              "nombre": est.nombre[i], "evaluacion": "2021–2025", **metricas(ev.o, s, MIN_EVAL)})
        # temporal con la serie histórica de la misma estación: 2001–2014 → 2017–2025
        if i in HIST and HIST[i] in M:
            h = pd.concat({"o": M[HIST[i]], "s": sat_en(pn, HIST[i])}, axis=1).loc["2001":"2014"]
            for metodo, s in {"crudo": x.s, "local_historico": aplicar(x.s, factores([h]))}.items():
                filas.append({"producto": pn, "escenario": "con estación (histórica)", "metodo": metodo, "id": i,
                              "nombre": est.nombre[i], "evaluacion": "2017–2025", **metricas(x.o, s, MIN_EVAL)})

T = pd.DataFrame(filas)
T.to_csv(P / "correccion_metricas.csv", index=False, float_format="%.4f")
pd.DataFrame(fac).to_csv(P / "correccion_factores.csv", index=False, float_format="%.4f")
R = (T.assign(abs_pbias=T.pbias_pct.abs())
     .groupby(["escenario", "producto", "metodo"], sort=False)
     .agg(estaciones=("kge", "count"), kge_mediana=("kge", "median"), kge_min=("kge", "min"),
          abs_pbias_medio=("abs_pbias", "mean"), r_mediana=("r", "median")).reset_index())
R.to_csv(P / "correccion_resumen.csv", index=False, float_format="%.4f")
ctl_out = {"productos": PRODUCTOS, "productos_no_disponibles": faltan, "factor_acotado": [F_MIN, F_MAX],
           "resumen": R.round(4).to_dict(orient="records"),
           "por_estacion": T.round(4).to_dict(orient="records")}
(P / "p6_correccion.json").write_text(json.dumps(ctl_out, ensure_ascii=False, indent=1))
print(R.round(3).to_string(index=False))
