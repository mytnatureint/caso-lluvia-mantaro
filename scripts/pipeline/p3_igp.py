"""Paso 3 · IGP-LAMAR frente a Huayao (SENAMHI), a 11 m, 2018-2025.

Qué mide:
- Concordancia mensual (meses válidos en las dos) y razón IGP/Huayao por año y por período
  (2018-2021 y 2022-2025).
- Distribución de los días por tamaño (clase según Huayao): razón de sumas por clase. Un déficit
  parejo en todas las clases y uno concentrado en los días más lluviosos son patrones distintos.
- Eventos perdidos: días con Huayao >= 5 mm e IGP < 0,3 mm (y al revés).
- Registro horario: horas sin dato, horas con lluvia, resolución (múltiplos de 0,254 mm, una
  basculada de 0,01 pulgadas) y meses con más de 24 h sin dato.
- Diccionario y metadatos del IGP: se registra si declaran cambios de sensor o mantenimiento.

No se atribuye una causa. Si la evidencia no la identifica, el resultado es «sin causa identificada».

Uso: python -I p3_igp.py <datos/crudos> <datos/procesados>
"""
import json
import re
import sys
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

C, P = Path(sys.argv[1]), Path(sys.argv[2])
CLASES = [0.05, 1, 5, 10, 20, 1000]
ETQ = ["0,05–1", "1–5", "5–10", "10–20", "> 20"]

D = pd.read_csv(P / "lluvia_diaria.csv", parse_dates=["fecha"], dtype={"id": str}).pivot(index="fecha", columns="id", values="pp_mm")
M = pd.read_csv(P / "lluvia_mensual.csv", parse_dates=["mes"], dtype={"id": str}).pivot(index="mes", columns="id", values="pp_mm")
H = pd.read_csv(P / "igp_horaria.csv", parse_dates=["inicio_hora_local_menos_7h"]).set_index("inicio_hora_local_menos_7h").rr_mm


def periodo(idx):
    return np.where(idx.year <= 2021, "2018–2021", "2022–2025")


# ---------- mensual ----------
hm = pd.concat({"huayao": M["112056"], "igp": M["IGP"]}, axis=1).dropna()
hm.to_csv(P / "igp_huayao_mensual.csv", float_format="%.3f")
anio = hm.groupby(hm.index.year).agg(huayao=("huayao", "sum"), igp=("igp", "sum"), meses=("igp", "size"))
anio["razon"] = anio.igp / anio.huayao

# ---------- diario ----------
j = D[["112056", "IGP"]].dropna().loc["2018":"2025"].set_axis(["h", "i"], axis=1)
j["periodo"] = periodo(j.index)
j["clase"] = pd.cut(j.h, CLASES, labels=ETQ)
cl = j.dropna(subset=["clase"]).groupby(["periodo", "clase"], observed=True).agg(dias=("h", "size"), huayao_mm=("h", "sum"), igp_mm=("i", "sum"))
cl["razon"] = cl.igp_mm / cl.huayao_mm
cl.reset_index().to_csv(P / "igp_por_clase.csv", index=False, float_format="%.3f")
ambos5 = j[(j.h >= 5) & (j.i >= 5)]
diaria_anual = pd.DataFrame({
    "mediana_razon_diaria_ambos_ge5": ambos5.i.div(ambos5.h).groupby(ambos5.index.year).median(),
    "dias_ambos_ge5": ambos5.groupby(ambos5.index.year).size(),
    "huayao_ge5_igp_lt03": j[(j.h >= 5) & (j.i < 0.3)].groupby(lambda t: t.year).size(),
    "igp_ge5_huayao_lt03": j[(j.i >= 5) & (j.h < 0.3)].groupby(lambda t: t.year).size(),
    "dias_ge1_huayao": j[j.h >= 1].groupby(lambda t: t.year).size(),
    "dias_ge1_igp": j[j.i >= 1].groupby(lambda t: t.year).size()}).fillna(0)

# ---------- horario ----------
hy = H.groupby(H.index.year)
lluv = H[H > 0]
mult = (np.abs(lluv / 0.254 - np.round(lluv / 0.254)) < 0.01)
mult25 = (np.abs(lluv / 0.25 - np.round(lluv / 0.25)) < 0.01) & ~mult
horaria = pd.DataFrame({
    "horas_sin_dato": hy.apply(lambda s: int(s.isna().sum())), "horas_con_lluvia": lluv.groupby(lluv.index.year).size(),
    "max_mm_h": hy.max(), "frac_multiplo_0254": mult.groupby(mult.index.year).mean(),
    "frac_mm_en_horas_ge5": lluv.groupby(lluv.index.year).apply(lambda w: w[w >= 5].sum() / w.sum())})
no_mult = lluv[~mult]
meses_res = {str(k): int(v) for k, v in no_mult.groupby(no_mult.index.to_period("M")).size().items() if v >= 5}
huecos = H.isna().resample("MS").sum()
huecos = {str(k.date())[:7]: int(v) for k, v in huecos[huecos > 24].items()}
A = anio.join(diaria_anual).join(horaria.loc[2018:])
A.to_csv(P / "igp_anual.csv", float_format="%.4f")

# ---------- diccionario y metadatos ----------
xml = zipfile.ZipFile(C / "igp/IGP_EstacionEMA_2018-2025_Metadatos.docx").read("word/document.xml").decode("utf-8", "ignore")
doc = re.sub(r"<[^>]+>", " ", xml.replace("</w:p>", "\n"))
frases = [f.strip() for f in re.split(r"(?<=[.;])\s+|\n", doc) if f.strip()]
claves = ["sensor", "mantenimiento", "calibra", "pluvi", "balanc", "reemplaz", "cambio", "instrument"]
en_metadatos = {k: [f for f in frases if k in f.lower()] for k in claves}

r = float(hm.corr().iloc[0, 1])
cl_d = {f"{p} · {c}": round(float(v), 3) for (p, c), v in cl.razon.items()}
ctl = {
    "meses_comunes": len(hm), "r_mensual": r, "razon_total": float(hm.igp.sum() / hm.huayao.sum()),
    "razon_hasta_2021": float(hm[:"2021"].igp.sum() / hm[:"2021"].huayao.sum()),
    "razon_desde_2022": float(hm["2022":].igp.sum() / hm["2022":].huayao.sum()),
    "razon_por_anio": {int(y): float(v) for y, v in anio.razon.items()},
    "razon_por_clase_diaria": cl_d,
    "eventos_perdidos_huayao_ge5_igp_lt03": {int(y): int(v) for y, v in diaria_anual.huayao_ge5_igp_lt03.items()},
    "dias_ge1mm": {int(y): [int(a), int(b)] for y, a, b in zip(diaria_anual.index, diaria_anual.dias_ge1_huayao, diaria_anual.dias_ge1_igp)},
    "resolucion": {"frac_multiplo_0254_por_anio": {int(y): round(float(v), 3) for y, v in horaria.frac_multiplo_0254.items()},
                   "meses_con_5_o_mas_horas_fuera_de_0254": meses_res,
                   "horas_fuera_de_0254_multiplo_de_025": int(mult25.sum()), "horas_fuera_de_0254": int((~mult).sum())},
    "meses_con_mas_de_24h_sin_dato": huecos,
    "metadatos_mencionan": en_metadatos,
    "lectura": [
        "El déficit desde 2022 aparece en todas las clases de tamaño y es mayor en los días más lluviosos.",
        "No hay eventos perdidos: el número de días con 1 mm o más es casi igual en las dos estaciones.",
        "El registro cambia de resolución (múltiplos de 0,25 mm) entre 2024-02 y 2024-05, después del inicio del déficit.",
        "Los metadatos nombran sensores solo en la definición general de una EMA; ni ellos ni el diccionario registran cambios de sensor, mantenimiento o calibración.",
    ],
    "causa": "sin causa identificada",
}
(P / "p3_igp.json").write_text(json.dumps(ctl, ensure_ascii=False, indent=1))
print(json.dumps(ctl, ensure_ascii=False, indent=1))
print(A.round(3).to_string())
