"""Paso 1 · Lee y consolida las series de lluvia del caso 3 en formato largo.

Series:
- SENAMHI recientes (mapa de estaciones, pestaña Tabla y descargas mensuales manuales):
  Huayao 112056, Jauja 111005, La Oroya 111046 y Cerro de Pasco 110037 diarias desde 2017;
  Marcapomacocha 472D9030 horaria desde 2015-06.
- SENAMHI históricas (TXT `qc*.txt` del descargador con login): las que estén en disco.
- IGP-LAMAR, EMA del Observatorio de Huancayo, horaria 2018-2025.

Reglas (auditoría del 29-10, sin cambios):
- «S/D» y -99.9 son faltantes; nunca se convierten en cero.
- Horarias: día con al menos 22 h válidas, escalado a 24 h (media horaria × 24).
- Marcapomacocha: día calendario de la fecha publicada (00-24 h), como en la primera corrida.
- IGP: hora local (UTC-5); día pluviométrico de 07 h del día D a 07 h del D+1, asignado a D.
  RR > 30 mm/h es el código de desborde 32,766 y pasa a faltante.
- Mes válido con al menos 90 % de días con dato; total = media diaria × días del mes.
- Si un día aparece en la tabla y en una descarga mensual, se conserva la tabla y se cuenta
  cuántos días difieren (control).

Uso: python -I p1_series.py <datos/crudos> <datos/procesados>
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

C, P = Path(sys.argv[1]), Path(sys.argv[2])
P.mkdir(parents=True, exist_ok=True)
S = C / "senamhi"

RECIENTES = {"472D9030": "Marcapomacocha", "110037": "Cerro de Pasco", "111046": "La Oroya",
             "111005": "Jauja", "112056": "Huayao"}
# Las 12 históricas que ofrece el descargador con login (DECISIONES 2026-10-28), por código de archivo.
HISTORICAS = {"155121": "Yantac", "155115": "Carhuacayán", "156126": "Huancalpi", "000625": "Acostambo",
              "000659": "Acobamba", "155231": "Ingenio", "000503": "Jauja", "000635": "Huayao",
              "000657": "Lircay", "000477": "Santa Ana", "000608": "Viques", "006200": "Salcabamba"}
IGP = {"id": "IGP", "nombre": "IGP Huancayo", "lat": -12.0401, "lon": -75.32049, "alt": 3329.0}
control = {"series": {}}


def mensual(s, completitud=0.9):
    """Total mensual escalado por días válidos; NaN si hay menos del 90 % de días."""
    g = s.resample("MS")
    dias = g.size().index.days_in_month
    tot = (g.mean() * dias).where(g.count() >= completitud * dias)
    return pd.DataFrame({"pp_mm": tot, "dias_validos": g.count().values, "dias_mes": dias})


def leer_tabla(f):
    return pd.read_csv(f, skiprows=1, skipfooter=1, engine="python", dtype=str)


def horaria_a_diaria(t, col_t, col_pp):
    """Serie diaria desde horaria: días con >= 22 h, escalados a 24 h."""
    g = t.groupby(col_t)[col_pp]
    return (g.mean() * 24).where(g.count() >= 22), g.count()


inv = pd.read_csv(S / "inventario_mantaro.csv", dtype=str)
filas_est, diarias = [], []

# ---------- SENAMHI recientes ----------
for cod, nom in RECIENTES.items():
    r = inv[inv.codigo == cod].iloc[0]
    d = S / "series_recientes"
    ctl = {}
    if cod == "472D9030":
        t = leer_tabla(next(d.glob(f"{cod}_*_tabla.csv")))
        t.columns = ["mes", "fecha", "hora", "t", "pp", "hr", "dir", "vel"]
        t["f"] = pd.to_datetime(t.fecha, format="%d/%m/%Y")
        t["pp"] = pd.to_numeric(t.pp, errors="coerce")
        ctl["filas_horarias"] = len(t)
        ctl["horas_duplicadas"] = int(t.duplicated(["f", "hora"]).sum())
        s, nh = horaria_a_diaria(t, "f", "pp")
        horas = nh
        tipo = "reciente_horaria"
    else:
        partes = []
        for f in sorted(d.glob(f"{cod}_*_tabla.csv")):
            t = leer_tabla(f)
            partes.append(t.iloc[:, [1, 5]].set_axis(["fecha", "pp"], axis=1).assign(origen="tabla"))
        for f in sorted(d.glob(f"{cod}_??????.csv")):  # descargas mensuales manuales
            lineas = f.read_text(encoding="utf-8-sig").splitlines()[2:]
            filas = [x.split(",") for x in lineas if x[:2] == "20" and len(x.split(",")) == 5]
            partes.append(pd.DataFrame([[x[0], x[4]] for x in filas], columns=["fecha", "pp"]).assign(origen="mensual"))
        t = pd.concat(partes, ignore_index=True)
        t["v"] = pd.to_numeric(t.pp, errors="coerce")  # "S/D" -> NaN
        dup = t[t.duplicated("fecha", keep=False)]
        conflictos = dup.groupby("fecha").v.agg(lambda x: x.nunique(dropna=False) > 1).sum() if len(dup) else 0
        ctl["dias_en_tabla_y_mensual"] = int(dup.fecha.nunique())
        ctl["dias_con_valor_distinto"] = int(conflictos)
        ctl["valores_SD"] = int(t.pp.str.strip().eq("S/D").sum())
        t = t.drop_duplicates("fecha")  # la tabla va primero
        s = t.v.set_axis(pd.to_datetime(t.fecha)).sort_index()
        horas = None
        tipo = "reciente_diaria"
    s = s.asfreq("D")
    ctl.update({"desde": str(s.index.min().date()), "hasta": str(s.index.max().date()), "dias": len(s),
                "dias_sin_dato": int(s.isna().sum()), "negativos": int((s < 0).sum()), "max_mm_dia": float(s.max())})
    control["series"][cod] = ctl
    filas_est.append({"id": cod, "nombre": nom, "serie": tipo, "codigo_archivo": r.codigo_anterior if isinstance(r.codigo_anterior, str) else "",
                      "lat": float(r.latitud), "lon": float(r.longitud), "alt": float(r.altitud_m)})
    df = pd.DataFrame({"id": cod, "fecha": s.index, "pp_mm": s.values})
    df["horas"] = horas.reindex(s.index).values if horas is not None else np.nan
    diarias.append(df)

# ---------- SENAMHI históricas ----------
presentes = {}
for f in sorted((S / "series_historicas").glob("qc*.txt")):
    cod = f.stem[-6:]
    t = pd.read_csv(f, sep=r"\s+", header=None, names=["y", "m", "d", "pp", "tmax", "tmin"], dtype=str)
    t["f"] = pd.to_datetime(dict(year=t.y.astype(int), month=t.m.astype(int), day=t.d.astype(int)), errors="coerce")
    v = pd.to_numeric(t.pp, errors="coerce")
    ctl = {"archivo": f.name, "filas": len(t), "fechas_invalidas": int(t.f.isna().sum()),
           "fechas_duplicadas": int(t.f.duplicated().sum()), "valores_menos_99_9": int((v == -99.9).sum())}
    v = v.where(v != -99.9)
    ctl["otros_negativos"] = int((v < 0).sum())
    s = v.set_axis(t.f)[lambda x: x.index.notna()]
    s = s[~s.index.duplicated()].sort_index().asfreq("D")
    ctl.update({"desde": str(s.index.min().date()), "hasta": str(s.index.max().date()), "dias": len(s),
                "dias_sin_dato": int(s.isna().sum()), "max_mm_dia": float(s.max())})
    sid = f"H{cod}"
    control["series"][sid] = ctl
    r = inv[inv.codigo_anterior == cod]
    r = r.iloc[0] if len(r) else inv[inv.codigo == cod].iloc[0]
    filas_est.append({"id": sid, "nombre": HISTORICAS.get(cod, r.nombre.title()), "serie": "historica", "codigo_archivo": cod,
                      "lat": float(r.latitud), "lon": float(r.longitud), "alt": float(r.altitud_m)})
    diarias.append(pd.DataFrame({"id": sid, "fecha": s.index, "pp_mm": s.values, "horas": np.nan}))
    presentes[cod] = f.name
control["historicas_presentes"] = presentes
control["historicas_faltantes"] = {c: n for c, n in HISTORICAS.items() if c not in presentes}

# ---------- IGP-LAMAR ----------
igp = pd.read_csv(C / "igp/IGP_EstacionEMA_data_2018_2025.csv")
igp["t"] = pd.to_datetime(igp[["year", "month", "day", "hour"]]) - pd.Timedelta(hours=7)
desborde = igp.RR > 30
control["series"]["IGP"] = {"filas_horarias": len(igp), "horas_duplicadas": int(igp.duplicated(["year", "month", "day", "hour"]).sum()),
                            "rr_nulo": int(igp.RR.isna().sum()), "rr_codigo_desborde": int(desborde.sum()),
                            "valores_rr_distintos_de_cero_mas_frecuentes": {f"{k:.3f}": int(v) for k, v in igp.RR[igp.RR > 0].round(3).value_counts().head(6).items()}}
igp.loc[desborde, "RR"] = np.nan
igp["dia"] = igp.t.dt.floor("D")
s, nh = horaria_a_diaria(igp, "dia", "RR")
s = s.asfreq("D")
control["series"]["IGP"].update({"desde": str(s.index.min().date()), "hasta": str(s.index.max().date()), "dias": len(s),
                                 "dias_sin_dato": int(s.isna().sum()), "max_mm_dia": float(s.max())})
igp[["t", "RR"]].rename(columns={"t": "inicio_hora_local_menos_7h", "RR": "rr_mm"}).to_csv(P / "igp_horaria.csv", index=False)
filas_est.append({"id": "IGP", "nombre": IGP["nombre"], "serie": "igp_horaria", "codigo_archivo": "", "lat": IGP["lat"], "lon": IGP["lon"], "alt": IGP["alt"]})
diarias.append(pd.DataFrame({"id": "IGP", "fecha": s.index, "pp_mm": s.values, "horas": nh.reindex(s.index).values}))

# ---------- salidas ----------
D = pd.concat(diarias, ignore_index=True)
D.to_csv(P / "lluvia_diaria.csv", index=False, float_format="%.3f")
M = []
for sid, g in D.groupby("id", sort=False):
    m = mensual(g.set_index("fecha").pp_mm)
    m.insert(0, "id", sid)
    M.append(m.rename_axis("mes").reset_index())
M = pd.concat(M, ignore_index=True)
M.to_csv(P / "lluvia_mensual.csv", index=False, float_format="%.3f")
est = pd.DataFrame(filas_est)
est.to_csv(P / "estaciones.csv", index=False)
for sid, g in M.groupby("id"):
    control["series"][sid]["meses_validos"] = int(g.pp_mm.notna().sum())
    control["series"][sid]["meses_validos_2017_2025"] = int(g[(g.mes >= "2017-01-01") & (g.mes <= "2025-12-01")].pp_mm.notna().sum())
(P / "p1_series.json").write_text(json.dumps(control, ensure_ascii=False, indent=1))
print(json.dumps(control, ensure_ascii=False, indent=1))
