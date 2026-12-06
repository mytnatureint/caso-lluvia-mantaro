"""Paso 2 · Control de calidad de las estaciones SENAMHI recientes, independiente de los productos.

Indicadores por estación y año (2017-2025, años con al menos 90 % de días):
- proporción de lecturas enteras entre los días con 1 mm o más (solo pluviómetros convencionales);
- días con lluvia (>= 1 mm) y días con lluvia menor que 1 mm, escalados a 365 días;
- razón frente a las vecinas: suma de la estación / suma de la media de sus vecinas en los meses
  válidos comunes (doble masa). Solo años con al menos 6 meses comunes.
- valores diarios negativos o mayores que 100 mm.

Regla de estado (registrada en DECISIONES.md, 2026-11-09):
1. Año con lecturas enteras: más del 50 % de los días con >= 1 mm tienen valor entero.
2. Cada año con lecturas enteras se compara con los años sin esa marca: razón frente a las vecinas
   del año / razón de los años sin marca. Si difiere en más del 50 %, el año queda «en revisión»:
   no se borra, pero no entra en las métricas. El umbral duplica, aproximadamente, la mayor
   variación entre períodos de los pares de estaciones sin años marcados (se reporta).
   Un año con lecturas enteras y menos de 6 meses comunes no se puede probar y queda en revisión
   por precaución.
3. Estado: «aceptada» sin años en revisión; «aceptada con nota» si quedan al menos 36 meses
   válidos fuera de revisión en 2017-2025; «excluida» si quedan menos.
Las estaciones que no registran lluvias menores que 1 mm se anotan, y la detección diaria de los
productos usa 1 mm como umbral para todas.

Uso: python -I p2_control_calidad.py <datos/crudos> <datos/procesados>
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

C, P = Path(sys.argv[1]), Path(sys.argv[2])
VENT = ("2017-01-01", "2025-12-31")
VECINOS = {"110037": ["472D9030", "111046"],  # Cerro de Pasco: puna y Alto Mantaro (handoff)
           "472D9030": ["111046", "111005"], "111046": ["472D9030", "111005"],
           "111005": ["112056", "111046"], "112056": ["111005", "111046"]}
CONVENCIONALES = ["110037", "111046", "111005", "112056"]
PERIODOS = [("2017", "2018"), ("2019", "2022"), ("2023", "2025")]  # solo para el control de pares
UMBRAL_ENTEROS, UMBRAL_SALTO, MESES_MIN = 0.5, 0.5, 36

est = pd.read_csv(P / "estaciones.csv", dtype={"id": str}).set_index("id")
D = pd.read_csv(P / "lluvia_diaria.csv", parse_dates=["fecha"], dtype={"id": str})
Mall = pd.read_csv(P / "lluvia_mensual.csv", parse_dates=["mes"], dtype={"id": str})
d = D.pivot(index="fecha", columns="id", values="pp_mm").loc[VENT[0]:VENT[1]]
M = Mall.pivot(index="mes", columns="id", values="pp_mm").loc[VENT[0]:VENT[1]]


def razon_anual(a, ref):
    j = pd.concat({"a": M[a], "r": M[ref].mean(axis=1, skipna=False)}, axis=1).dropna()
    g = j.groupby(j.index.year).agg(a=("a", "sum"), r=("r", "sum"), n=("a", "size"))
    return g, j


filas, dm = [], []
for sid, vec in VECINOS.items():
    s = d[sid]
    g = s.groupby(s.index.year)
    ok = g.count() / g.size() >= 0.9
    lluvia = s[s >= 1]
    ent = lluvia.groupby(lluvia.index.year).apply(lambda x: float(((x % 1) == 0).mean()))
    nll = lluvia.groupby(lluvia.index.year).size()
    raz, j = razon_anual(sid, vec)
    acum = j.cumsum()
    dm.append(pd.DataFrame({"id": sid, "mes": acum.index, "acum_est_mm": acum.a.values, "acum_vecinas_mm": acum.r.values}))
    for y in sorted(set(s.index.year)):
        sy = s[str(y)]
        n = int(sy.count())
        filas.append({
            "id": sid, "anio": y, "dias_validos": n, "anio_completo": bool(ok.get(y, False)),
            "frac_enteros": ent.get(y, np.nan) if sid in CONVENCIONALES else np.nan, "dias_ge1mm": int(nll.get(y, 0)),
            "dias_lluvia_ge1_365": 365 * (sy >= 1).sum() / n if n else np.nan,
            "dias_lluvia_menor1_365": 365 * ((sy > 0) & (sy < 1)).sum() / n if n else np.nan,
            "meses_comunes_vecinas": int(raz.n.get(y, 0)),
            "razon_vecinas": float(raz.a[y] / raz.r[y]) if raz.n.get(y, 0) >= 6 else np.nan,
            "negativos": int((sy < 0).sum()), "mayores_100mm": int((sy > 100).sum())})
A = pd.DataFrame(filas)
A["lecturas_enteras"] = (A.frac_enteros > UMBRAL_ENTEROS) & (A.dias_ge1mm >= 30)

# Control: variación de la razón entre períodos para pares de estaciones sin años marcados
marcadas = set(A.loc[A.lecturas_enteras, "id"])
limpias = [s for s in VECINOS if s not in marcadas]
var_pares = {}
for i, a in enumerate(limpias):
    for b in limpias[i + 1:]:
        j = M[[a, b]].dropna()
        r = [j.loc[p0:p1, a].sum() / j.loc[p0:p1, b].sum() for p0, p1 in PERIODOS if len(j.loc[p0:p1]) >= 6]
        var_pares[f"{est.nombre[a]} / {est.nombre[b]}"] = float(max(r) / min(r) - 1)
var_max = max(var_pares.values())

# Regla de estado
revision = pd.DataFrame(False, index=M.index, columns=list(VECINOS))
estado, detalle = {}, {}
for sid in VECINOS:
    a = A[A.id == sid].set_index("anio")
    anios_ent = [int(y) for y in a.index[a.lecturas_enteras]]
    raz, _ = razon_anual(sid, VECINOS[sid])
    info = {"anios_lecturas_enteras": anios_ent, "anios_en_revision": []}
    if anios_ent:
        fuera = raz[~raz.index.isin(anios_ent)]
        r_fuera = fuera.a.sum() / fuera.r.sum()
        info.update({"razon_vecinas_anios_sin_marca": float(r_fuera), "meses_comunes_sin_marca": int(fuera.n.sum()), "por_anio": {}})
        for y in anios_ent:
            n = int(raz.n.get(y, 0))
            if n >= 6:
                dif = float(raz.a[y] / raz.r[y] / r_fuera - 1)
                rev = abs(dif) > UMBRAL_SALTO
                info["por_anio"][y] = {"meses_comunes": n, "razon_vecinas": float(raz.a[y] / raz.r[y]), "diferencia": dif,
                                       "resultado": "en revisión" if rev else "sin salto"}
            else:
                rev = True
                info["por_anio"][y] = {"meses_comunes": n, "resultado": "en revisión por precaución (sin prueba)"}
            if rev:
                info["anios_en_revision"].append(y)
        en = raz[raz.index.isin(info["anios_en_revision"])]
        if len(en):
            info["razon_vecinas_anios_en_revision"] = float(en.a.sum() / en.r.sum())
        revision.loc[revision.index.year.isin(info["anios_en_revision"]), sid] = True
    validos = M[sid].notna()
    fuera_rev = int((validos & ~revision[sid]).sum())
    info["meses_validos_2017_2025"] = int(validos.sum())
    info["meses_validos_fuera_de_revision"] = fuera_rev
    sin_traza = A[(A.id == sid) & A.anio_completo].dias_lluvia_menor1_365.median()
    notas = []
    if info["anios_en_revision"]:
        notas.append(f"años {', '.join(map(str, info['anios_en_revision']))} en revisión por lecturas enteras y salto de doble masa (o sin meses para probarlo)")
    sin_salto = [y for y in anios_ent if y not in info["anios_en_revision"]]
    if sin_salto:
        notas.append(f"lecturas enteras sin salto de doble masa en {', '.join(map(str, sin_salto))}")
    if sin_traza < 10:
        notas.append(f"casi no registra lluvias menores que 1 mm (mediana {sin_traza:.0f} días al año)")
    info["dias_menor1mm_mediana"] = float(sin_traza)
    estado[sid] = ("aceptada" if not info["anios_en_revision"] else
                   "aceptada con nota" if fuera_rev >= MESES_MIN else "excluida")
    info["estado"], info["nota"] = estado[sid], "; ".join(notas)
    detalle[sid] = info

# Salidas
A.to_csv(P / "cc_anual.csv", index=False, float_format="%.4f")
pd.concat(dm).to_csv(P / "cc_doble_masa.csv", index=False, float_format="%.2f")
Mall["en_revision"] = False
for sid in VECINOS:
    yrs = detalle[sid]["anios_en_revision"]
    Mall.loc[(Mall.id == sid) & Mall.mes.dt.year.isin(yrs), "en_revision"] = True
Mall.to_csv(P / "lluvia_mensual_cc.csv", index=False, float_format="%.3f")
D["en_revision"] = False
for sid in VECINOS:
    D.loc[(D.id == sid) & D.fecha.dt.year.isin(detalle[sid]["anios_en_revision"]), "en_revision"] = True
D.to_csv(P / "lluvia_diaria_cc.csv", index=False, float_format="%.3f")
E = pd.DataFrame([{"id": s, "nombre": est.nombre[s], **{k: v for k, v in detalle[s].items() if not isinstance(v, (list, dict))},
                   "anios_en_revision": " ".join(map(str, detalle[s]["anios_en_revision"]))} for s in VECINOS])
E.to_csv(P / "cc_estado.csv", index=False, float_format="%.4f")
ctl = {"reglas": {"umbral_lecturas_enteras": UMBRAL_ENTEROS, "umbral_salto_doble_masa": UMBRAL_SALTO, "meses_minimos": MESES_MIN},
       "variacion_entre_periodos_pares_sin_marca": var_pares, "variacion_maxima_pares": var_max,
       "frac_enteros_rango_estaciones_sin_marca": [float(A[A.id.isin(limpias)].frac_enteros.min()), float(A[A.id.isin(limpias)].frac_enteros.max())],
       "valores_negativos": int(A.negativos.sum()), "valores_mayores_100mm": int(A.mayores_100mm.sum()),
       "estaciones": {f"{s} {est.nombre[s]}": detalle[s] for s in VECINOS}}
(P / "p2_control_calidad.json").write_text(json.dumps(ctl, ensure_ascii=False, indent=1))
print(json.dumps(ctl, ensure_ascii=False, indent=1))
print(A[A.anio_completo].pivot(index="anio", columns="id", values="frac_enteros").round(2).to_string())
