"""Figuras del caso 3 (las mismas de la página del caso). Solo dibuja; los cálculos están en scripts/pipeline.

Uso: python figuras.py <datos> <carpeta_salida>

Con los datos de datos/procesados del repositorio genera fig3_regimen, fig4_gradiente, fig5_tablero, fig9_correccion
y fig6_igp_clases. fig1_mapa necesita la cartografía de datos/crudos (scripts/descarga). fig2, fig7 y fig8 necesitan
las series de SENAMHI (datos/procesados/lluvia_*.csv y afines), que no se redistribuyen: se dibujan solo si existen.
"""
import json
import sys
from pathlib import Path

import geopandas as gpd
import matplotlib as mpl
import matplotlib.patheffects as pe
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import rasterio
import xarray as xr
from matplotlib import font_manager as fm
from matplotlib.colors import LightSource, LinearSegmentedColormap
from matplotlib.patches import Patch
from rasterio.features import rasterize
from rasterio.transform import from_origin
from rasterio.warp import Resampling, reproject

D = Path(sys.argv[1])
C, P = D / "crudos", D / "procesados"
OUT = Path(sys.argv[2])
OUT.mkdir(parents=True, exist_ok=True)
for f in Path.home().joinpath("Library/Fonts").glob("*"):
    if any(k in f.name for k in ("Sora", "IBMPlexSans", "JetBrainsMono")):
        try:
            fm.fontManager.addfont(str(f))
        except Exception:
            pass
mpl.rcParams.update({"font.family": "IBM Plex Sans", "axes.edgecolor": "#757d74", "axes.labelcolor": "#56615a",
                     "xtick.color": "#56615a", "ytick.color": "#56615a", "axes.spines.top": False,
                     "axes.spines.right": False, "axes.formatter.use_locale": False})
MONO = "JetBrains Mono"
HALO = [pe.withStroke(linewidth=3, foreground="#ffffff")]
MENOS = "−"

# Tokens de marca (myt-marca v1.6)
INK, INK6, GRID, LINE3, SURF100 = "#132019", "#56615a", "#e6e4dd", "#757d74", "#f5f4f0"
SIGNAL = "#0f8a5f"
SENAMHI_C, IGP_C, PISCO_C = "#006c66", "#757d74", "#c66b00"  # --seq-7 / --neutral-500 / --cat-4
CHIRPS_C = "#0075d2"  # --cat-1
SAT = "CHIRPS v2"
V3, V3_C = "CHIRPS v3", "#8d1767"  # --cat-3
DIA = {"v2": SAT + " diario", "v3_sat": "CHIRPS v3 SAT", "v3_rnl": "CHIRPS v3 RNL"}
ALERTA = "#af2b25"  # --cat-6
AGUA = "#628fbc"
SEQ = ["#d0faf6", "#b1e7e2", "#8ad4cd", "#56bfb6", "#04a69d", "#008a82", "#006c66", "#02524d", "#0a3835"]
CMAP_SEQ = LinearSegmentedColormap.from_list("seq", SEQ)
CP = "110037"


def coma(x, d=0, signo=False):
    s = f"{x:+,.{d}f}" if signo else f"{x:,.{d}f}"
    return s.replace(",", " ").replace(".", ",").replace("-", MENOS)


def ejes_coma(ax, eje="y", d=0):
    fmt = mpl.ticker.FuncFormatter(lambda v, _: coma(v, d))
    (ax.yaxis if eje == "y" else ax.xaxis).set_major_formatter(fmt)


# ---------- datos procesados ----------
def opc(nombre, **kw):
    """Series derivadas de SENAMHI: no están en el repositorio; las figuras que las usan se saltan."""
    f = P / nombre
    if not f.exists():
        return None
    return pd.read_csv(f, dtype={"id": str}, **kw) if "index_col" not in kw else pd.read_csv(f, **kw)


est = pd.read_csv(P / "estaciones.csv", dtype={"id": str}).set_index("id")
cc = pd.read_csv(P / "cc_estado.csv", dtype={"id": str}).set_index("id")
cca = opc("cc_anual.csv")
dm = opc("cc_doble_masa.csv", parse_dates=["mes"])
p2 = json.loads((P / "p2_control_calidad.json").read_text())
p3 = json.loads((P / "p3_igp.json").read_text())
p4 = json.loads((P / "p4_comparacion.json").read_text())
hm = opc("igp_huayao_mensual.csv", parse_dates=["mes"], index_col="mes")
clase = pd.read_csv(P / "igp_por_clase.csv")
met = pd.read_csv(P / "metricas_productos.csv", dtype={"id": str})
clim = pd.read_csv(P / "climatologia_productos.csv", dtype={"id": str})
M = opc("lluvia_mensual_cc.csv", parse_dates=["mes"])
p5 = json.loads((P / "p5_pixeles.json").read_text())
coin = pd.read_csv(P / "coincidencia_huayao_igp.csv")
coin_a = opc("coincidencia_huayao_igp_anual.csv")
HAY_SAT = SAT in p4["productos_leidos"]
HAY_V3 = V3 in p4["productos_leidos"]
cor_r = pd.read_csv(P / "correccion_resumen.csv") if (P / "correccion_resumen.csv").exists() else None
cor_m = pd.read_csv(P / "correccion_metricas.csv", dtype={"id": str}) if cor_r is not None else None

REC = ["472D9030", "110037", "111046", "111005", "112056"]
orden = sorted(REC, key=lambda c: -est.alt[c])
nota = {c: (" (con nota)" if cc.estado[c] == "aceptada con nota" else "") for c in REC}

# ---------- cifras.json ----------
pis = met[(met.producto == "PISCOp v3") & (met.escala == "mensual")].set_index(["periodo", "id"])
cifras = {"estaciones": {}, "historicas": {}}
for c in REC:
    k = clim[(clim.periodo == "2017–2025") & (clim.id == c) & (clim.producto == "PISCOp v3")].sort_values("mes")
    m = pis.loc[("2017–2025", c)]
    cifras["estaciones"][c] = {
        "nombre": est.nombre[c], "lat": est.lat[c], "lon": est.lon[c], "alt": est.alt[c],
        "estado": cc.estado[c], "nota": cc.nota[c] if isinstance(cc.nota[c], str) else "",
        "en_revision": False, "anios_en_revision": cc.anios_en_revision[c] if isinstance(cc.anios_en_revision[c], str) else "",
        "meses_validos": int(m.n), "anual_est_mm": float(k.estacion_mm.sum()), "anual_pisco_mm": float(k.producto_mm.sum()),
        "pbias_pisco_pct": float(m.pbias_pct), "r_mensual": float(m.r), "kge_pisco": float(m.kge),
        "clim_est": k.estacion_mm.round(2).tolist(), "clim_pisco": k.producto_mm.round(2).tolist()}
    if HAY_SAT:
        ks = clim[(clim.periodo == "2017–2025") & (clim.id == c) & (clim.producto == SAT)].sort_values("mes")
        ms = met[(met.producto == SAT) & (met.escala == "mensual") & (met.periodo == "2017–2025") & (met.id == c)].iloc[0]
        cifras["estaciones"][c].update({"anual_chirps_mm": float(ks.producto_mm.sum()), "clim_chirps": ks.producto_mm.round(2).tolist(),
                                        "pbias_chirps_pct": float(ms.pbias_pct), "r_chirps": float(ms.r), "kge_chirps": float(ms.kge)})
        dd = met[(met.producto == SAT + " diario") & (met.escala == "diaria") & (met.periodo == "2017–2025") & (met.id == c)]
        if len(dd) and pd.notna(dd.iloc[0].pod):
            cifras["estaciones"][c].update({"pod_chirps": float(dd.iloc[0].pod), "far_chirps": float(dd.iloc[0].far),
                                            "r_diario_chirps": float(dd.iloc[0].r)})
def _m(prod, esc, per, c):
    x = met[(met.producto == prod) & (met.escala == esc) & (met.periodo == per) & (met.id == c)]
    return x.iloc[0] if len(x) else None


for c in REC:
    e = cifras["estaciones"][c]
    if HAY_V3:
        ks = clim[(clim.periodo == "2017–2025") & (clim.id == c) & (clim.producto == V3)].sort_values("mes")
        mv = _m(V3, "mensual", "2017–2025", c)
        e.update({"anual_v3_mm": float(ks.producto_mm.sum()), "pbias_v3_pct": float(mv.pbias_pct), "r_v3": float(mv.r), "kge_v3": float(mv.kge)})
    for k, prod in DIA.items():
        d = _m(prod, "diaria", "2017–2025", c)
        if d is not None and pd.notna(d.pod):
            e.update({f"pod_{k}": float(d.pod), f"far_{k}": float(d.far), f"csi_{k}": float(d.csi), f"r_dia_{k}": float(d.r), f"kge_dia_{k}": float(d.kge)})
for c in ["H000503", "H000635"]:
    m = pis.loc[("2001–2014", c)]
    cifras["historicas"][c] = {"nombre": est.nombre[c], "meses": int(m.n), "pbias_pisco_pct": float(m.pbias_pct),
                               "r_mensual": float(m.r), "kge_pisco": float(m.kge)}
    if HAY_SAT:
        ms = met[(met.producto == SAT) & (met.escala == "mensual") & (met.periodo == "2001–2014") & (met.id == c)].iloc[0]
        cifras["historicas"][c].update({"pbias_chirps_pct": float(ms.pbias_pct), "kge_chirps": float(ms.kge), "r_chirps": float(ms.r)})
ref = cifras["estaciones"]["112056"]["anual_est_mm"]
cifras["razon_frente_a_huayao"] = {e["nombre"]: e["anual_est_mm"] / ref for e in cifras["estaciones"].values()}
cifras["huayao_igp"] = {"meses": p3["meses_comunes"], "r": p3["r_mensual"], "razon_igp_huayao": p3["razon_total"],
                        "razon_por_anio": p3["razon_por_anio"], "razon_hasta_2021": p3["razon_hasta_2021"],
                        "razon_desde_2022": p3["razon_desde_2022"], "razon_por_clase": p3["razon_por_clase_diaria"],
                        "eventos_perdidos": int(sum(p3["eventos_perdidos_huayao_ge5_igp_lt03"].values())),
                        "meses_resolucion_025": list(p3["resolucion"]["meses_con_5_o_mas_horas_fuera_de_0254"]),
                        "causa": p3["causa"]}
SERIES = all(x is not None for x in (cca, dm, hm, M, coin_a))
cpj = p2["estaciones"][f"{CP} {est.nombre[CP]}"]
if SERIES:
    fe = cca[cca.anio_completo & cca.id.isin(["111046", "111005", "112056"])].frac_enteros
    cifras["cerro_de_pasco"] = {
        "estado": cpj["estado"], "anios_en_revision": cpj["anios_en_revision"],
        "razon_vecinas_en_revision": cpj["razon_vecinas_anios_en_revision"], "razon_vecinas_sin_marca": cpj["razon_vecinas_anios_sin_marca"],
        "frac_enteros_max_en_revision": float(cca[(cca.id == CP) & cca.anio.isin(cpj["anios_en_revision"])].frac_enteros.max()),
        "frac_enteros_min_en_revision": float(cca[(cca.id == CP) & cca.anio.isin(cpj["anios_en_revision"])].frac_enteros.min()),
        "frac_enteros_otras": [float(fe.min()), float(fe.max())], "meses_fuera_de_revision": cpj["meses_validos_fuera_de_revision"],
        "dias_menor1mm_mediana": cpj["dias_menor1mm_mediana"], "variacion_maxima_pares": p2["variacion_maxima_pares"],
        "pbias_pisco_antes": p4["piscop_con_meses_en_revision"][CP]["pbias_pct"], "meses_antes": p4["piscop_con_meses_en_revision"][CP]["n"],
        "pbias_pisco_despues": cifras["estaciones"][CP]["pbias_pisco_pct"]}
cifras["productos"] = {"leidos": list(p4["productos_leidos"]), "pendientes": p4["productos_pendientes"]}
cifras["pixeles"] = {k: {kk: vv for kk, vv in v.items() if kk != "lluvia_en_pixel_de_estacion"} for k, v in p5["producto"].items()}
cifras["coincidencia"] = {f"{r.producto} · {r.periodo}": {"razon_huayao": r.razon_huayao, "razon_igp": r.razon_igp,
                                                          "kge_huayao": r.kge_huayao, "kge_igp": r.kge_igp} for r in coin.itertuples()}
if cor_r is not None:
    cifras["correccion"] = {f"{r.escenario} · {r.producto} · {r.metodo}": {"estaciones": int(r.estaciones), "kge_mediana": r.kge_mediana,
                            "kge_min": r.kge_min, "abs_pbias_medio": r.abs_pbias_medio} for r in cor_r.itertuples()}
json.dump(cifras, open(OUT / "cifras.json", "w"), ensure_ascii=False, indent=1)

if (C / "dem/copernicus_glo30_mantaro.tif").exists() and (C / "senamhi/inventario_mantaro.csv").exists():
    # ---------- Fig. 1 · mapa ----------
    cuenca = gpd.read_file(C / "ana_hidrografia/mantaro_ana_paginado.geojson").to_crs(4326)
    rios = gpd.read_file(C / "ana_hidrografia/rios_ana_4996_paginado.geojson").to_crs(4326)
    inv = pd.read_csv(C / "senamhi/inventario_mantaro.csv", dtype=str)
    HIST10 = ["155121", "155115", "156126", "000625", "000659", "155231", "000657", "000477", "000608", "006200"]
    hist = inv[inv.codigo_ficha.isin(HIST10)].drop_duplicates("codigo_ficha")
    hist = hist.assign(lat=pd.to_numeric(hist.latitud), lon=pd.to_numeric(hist.longitud))
    with rasterio.open(C / "dem/copernicus_glo30_mantaro.tif") as s:
        f8 = 8
        dem = s.read(1, out_shape=(s.height // f8, s.width // f8)).astype(float)
        b = s.bounds
        tr = from_origin(b.left, b.top, (b.right - b.left) / dem.shape[1], (b.top - b.bottom) / dem.shape[0])
    dem[dem < -1000] = np.nan
    dentro = rasterize([(cuenca.union_all(), 1)], out_shape=dem.shape, transform=tr).astype(bool)
    hs = LightSource(azdeg=315, altdeg=40).hillshade(np.nan_to_num(dem, nan=np.nanmin(dem)), vert_exag=0.00025 * 111000 / 30, dx=1, dy=1)
    ext = (b.left, b.right, b.bottom, b.top)
    CAPA = V3 if HAY_V3 else SAT if HAY_SAT else "PISCOp v3"
    an = xr.open_dataarray(P / p4["capas_mapa"][CAPA]["archivo"])
    lo, la = an.longitude.values, an.latitude.values
    dlo, dla = abs(lo[1] - lo[0]), abs(la[1] - la[0])
    ctr = from_origin(lo.min() - dlo / 2, la.max() + dla / 2, dlo, dla)
    cv = (an.values if la[0] > la[-1] else an.values[::-1]).astype("float32")
    cfino = np.full(dem.shape, np.nan, "float32")
    reproject(cv, cfino, src_transform=ctr, src_crs="EPSG:4326", dst_transform=tr, dst_crs="EPSG:4326",
              resampling=Resampling.nearest, src_nodata=np.nan, dst_nodata=np.nan)
    cfino[~dentro] = np.nan

    fig, ax = plt.subplots(figsize=(7.2, 7.6), dpi=220)
    ax.imshow(np.where(dentro, hs, np.nan), extent=ext, cmap="Greys_r", vmin=0.15, vmax=1.0, alpha=0.9, zorder=1)
    im = ax.imshow(cfino, extent=ext, cmap=CMAP_SEQ, vmin=400, vmax=1400, alpha=0.62, zorder=2, interpolation="nearest")
    cuenca.boundary.plot(ax=ax, color=INK, lw=1.1, zorder=3)
    rios.plot(ax=ax, color=AGUA, lw=0.7, zorder=3)
    ax.scatter(hist.lon, hist.lat, s=34, facecolor="white", edgecolor=INK, lw=1.1, zorder=5)
    igp = est.loc["IGP"]
    ax.scatter(igp.lon, igp.lat, s=230, marker="D", facecolor=IGP_C, edgecolor="white", lw=1.2, zorder=5)  # bajo Huayao, a 11 m
    off = {"472D9030": (-0.08, -0.1, "right"), "110037": (0.07, 0.03, "left"), "111046": (-0.07, -0.08, "right"),
           "111005": (0.07, 0.04, "left"), "112056": (-0.08, -0.1, "right")}
    for c in REC:
        e = est.loc[c]
        ax.scatter(e.lon, e.lat, s=95, facecolor=SIGNAL, edgecolor="white", lw=1.5, zorder=7)
        dx, dy, ha = off[c]
        ax.text(e.lon + dx, e.lat + dy, f"{e.nombre}\n{coma(e.alt)} m", fontsize=8.5, ha=ha, va="center",
                color=INK, path_effects=HALO, zorder=8, linespacing=1.1)
    ax.text(igp.lon + 0.09, igp.lat, "IGP Huancayo", fontsize=8, color=IGP_C, ha="left", va="top", path_effects=HALO, zorder=8, fontweight="bold")
    x0, y0, x1, y1 = cuenca.total_bounds
    ax.set_xlim(x0 - 0.15, x1 + 0.15)
    ax.set_ylim(y0 - 0.1, y1 + 0.1)
    ax.set_aspect(1 / np.cos(np.deg2rad((y0 + y1) / 2)))
    ax.set_axis_off()
    cax = ax.inset_axes([0.62, 0.95, 0.34, 0.022])
    cb = fig.colorbar(im, cax=cax, orientation="horizontal", ticks=[400, 800, 1200])
    cb.outline.set_visible(False)
    cax.tick_params(labelsize=7.5, length=0)
    cax.xaxis.set_major_formatter(mpl.ticker.FuncFormatter(lambda v, _: coma(v)))
    cax.set_title(f"Lluvia media anual {CAPA}, 2017–2025, mm", fontsize=7.5, color=INK6, pad=3)
    # acercamiento al píxel de Huancayo: Huayao (SENAMHI) y el IGP comparten píxel
    h = est.loc["112056"]
    r_z = 0.13
    axz = ax.inset_axes([0.0, 0.03, 0.33, 0.33])
    axz.imshow(cv, extent=(lo.min() - dlo / 2, lo.max() + dlo / 2, la.min() - dla / 2, la.max() + dla / 2),
               cmap=CMAP_SEQ, vmin=400, vmax=1400, interpolation="nearest", origin="upper")
    for x in np.arange(lo.min() - dlo / 2, lo.max() + dlo, dlo):
        axz.axvline(x, color="white", lw=0.6)
    for y in np.arange(la.min() - dla / 2, la.max() + dla, dla):
        axz.axhline(y, color="white", lw=0.6)
    ii, jj = np.abs(la - h.lat).argmin(), np.abs(lo - h.lon).argmin()
    axz.add_patch(plt.Rectangle((lo[jj] - dlo / 2, la[ii] - dla / 2), dlo, dla, fill=False, ec=INK, lw=1.6))
    axz.scatter(igp.lon, igp.lat, s=120, marker="D", facecolor=IGP_C, edgecolor="white", lw=1, zorder=5)
    axz.scatter(h.lon, h.lat, s=40, facecolor=SIGNAL, edgecolor="white", lw=1, zorder=6)
    axz.set_xlim(h.lon - r_z, h.lon + r_z)
    axz.set_ylim(h.lat - r_z, h.lat + r_z)
    axz.set_xticks([])
    axz.set_yticks([])
    for sp in axz.spines.values():
        sp.set_color(INK)
        sp.set_linewidth(0.8)
    km = p5["producto"][CAPA]["tamano_pixel_km"][0]
    axz.set_title(f"Un píxel ≈ {coma(km, 1)} km: Huayao e IGP", fontsize=7.5, color=INK, pad=3)
    ax.indicate_inset_zoom(axz, edgecolor=INK, lw=0.6)
    fig.savefig(OUT / "fig1_mapa.png", bbox_inches="tight", pad_inches=0.05, transparent=True)
    plt.close(fig)


if SERIES:
    # ---------- Fig. 2 · Huayao frente a IGP ----------
    fig = plt.figure(figsize=(12.1, 3.7), dpi=200)
    gs = fig.add_gridspec(1, 2, width_ratios=[3.3, 1], wspace=0.18)
    a1, a2 = fig.add_subplot(gs[0]), fig.add_subplot(gs[1])
    Mw = M.pivot(index="mes", columns="id", values="pp_mm").loc["2018-01-01":"2025-12-01"]
    a1.plot(Mw.index, Mw["112056"], color=SENAMHI_C, lw=1.8, label="Huayao · SENAMHI (pluviómetro convencional)")
    a1.plot(Mw.index, Mw["IGP"], color=IGP_C, lw=1.8, label="IGP-LAMAR · estación automática")
    a1.set_ylabel("mm/mes")
    a1.grid(axis="y", color=GRID)
    a1.legend(frameon=False, fontsize=9, loc="upper left", ncol=2)
    a1.set_ylim(0, 260)
    mx = 250
    a2.plot([0, mx], [0, mx], color=LINE3, lw=0.8, ls="--")
    a2.scatter(hm.huayao, hm.igp, s=16, color=IGP_C, alpha=0.75, edgecolor="none")
    a2.set_xlim(0, mx)
    a2.set_ylim(0, mx)
    a2.set_aspect("equal")
    a2.set_xlabel("Huayao, mm/mes")
    a2.set_ylabel("IGP, mm/mes")
    hu = cifras["huayao_igp"]
    a2.text(8, mx - 12, f"IGP / Huayao\n2018–2021: {coma(hu['razon_hasta_2021'] * 100)} %\n2022–2025: {coma(hu['razon_desde_2022'] * 100)} %",
            fontsize=8.5, family=MONO, va="top", color=INK)
    for a in (a1, a2):
        a.tick_params(labelsize=8.5)
    fig.savefig(OUT / "fig2_huayao_igp.png", bbox_inches="tight", pad_inches=0.05, transparent=True)
    plt.close(fig)


# ---------- Fig. 3 · régimen: estación frente a PISCOp y CHIRPS v2 (web: 2 × 3, leyenda en la sexta celda) ----------
BANDA = "#ecebe5"
fig, axs = plt.subplots(2, 3, figsize=(7.2, 5.5), dpi=280, sharey=True)
mes = np.arange(1, 13)
for a, c in zip(axs.flat, orden):
    e = cifras["estaciones"][c]
    a.axvspan(0.5, 3.5, color=BANDA, lw=0, zorder=0)
    a.axvspan(11.5, 12.5, color=BANDA, lw=0, zorder=0)
    a.bar(mes, e["clim_est"], color=SEQ[6], width=0.75, zorder=2)
    a.plot(mes, e["clim_pisco"], color=PISCO_C, lw=1.6, marker="o", ms=2.5, zorder=3)
    if HAY_SAT:
        a.plot(mes, e["clim_chirps"], color=CHIRPS_C, lw=2, marker="o", ms=3, zorder=4)
    sg = f"CHIRPS v2 {coma(e['pbias_chirps_pct'], 0, True)}\u00a0%" if HAY_SAT else f"sesgo {coma(e['pbias_pisco_pct'], 0, True)}\u00a0%"
    a.set_title(f"{e['nombre']}{nota[c]}\n{coma(e['alt'])} m · {sg}", fontsize=9, color=INK, loc="left")
    a.set_xlim(0.5, 12.5)
    a.set_xticks([1, 4, 7, 10], ["ene", "abr", "jul", "oct"])
    a.tick_params(labelsize=8.5)
    a.yaxis.set_major_formatter(mpl.ticker.FuncFormatter(lambda v, _: coma(v)))
    a.grid(axis="y", color=GRID, zorder=0)
for a in axs[:, 0]:
    a.set_ylabel("mm/mes", fontsize=9)
ley = axs.flat[5]
ley.set_axis_off()
ley.legend(handles=[Patch(color=SEQ[6], label="Estación de SENAMHI"),
                    mpl.lines.Line2D([], [], color=PISCO_C, lw=1.6, marker="o", ms=2.5, label="PISCOp v3 en el píxel"),
                    mpl.lines.Line2D([], [], color=CHIRPS_C, lw=2, marker="o", ms=3, label="CHIRPS v2 en el píxel"),
                    Patch(color=BANDA, label="Temporada de lluvias\n(diciembre a marzo)")],
           loc="center left", bbox_to_anchor=(0.0, 0.5), frameon=False, fontsize=8.5, handlelength=1.6,
           title="Media mensual 2017–2025.\nEl % es el sesgo anual\nde CHIRPS v2.", title_fontsize=8.5, alignment="left")
fig.subplots_adjust(wspace=0.12, hspace=0.5)
fig.savefig(OUT / "fig3_regimen.png", bbox_inches="tight", pad_inches=0.05, transparent=True)
plt.close(fig)

# ---------- Fig. 4 · gradiente altitudinal (web: con leyenda) ----------
fig, ax = plt.subplots(figsize=(6.4, 4.6), dpi=280)
for c in orden:
    e = cifras["estaciones"][c]
    ax.plot([e["anual_est_mm"], e["anual_pisco_mm"]], [e["alt"], e["alt"]], color=LINE3, lw=1, zorder=1)
    ax.scatter(e["anual_est_mm"], e["alt"], s=70, color=SEQ[6], zorder=3)
    ax.scatter(e["anual_pisco_mm"], e["alt"], s=70, facecolor="white", edgecolor=PISCO_C, lw=2, zorder=3)
    xs = [e["anual_est_mm"], e["anual_pisco_mm"]]
    if HAY_SAT:
        ax.plot([e["anual_est_mm"], e["anual_chirps_mm"]], [e["alt"]] * 2, color=CHIRPS_C, lw=1, alpha=0.5, zorder=1)
        ax.scatter(e["anual_chirps_mm"], e["alt"], s=70, marker="s", color=CHIRPS_C, zorder=4)
        xs.append(e["anual_chirps_mm"])
    if HAY_V3:
        ax.scatter(e["anual_v3_mm"], e["alt"] + 18, s=60, marker="^", color=V3_C, zorder=4)
        xs.append(e["anual_v3_mm"])
    ax.text(min(xs) - 25, e["alt"], e["nombre"] + nota[c], fontsize=9, ha="right", va="center", color=INK)
L2 = mpl.lines.Line2D
ley = [L2([], [], ls="", marker="o", ms=8, color=SEQ[6], label="Estación de SENAMHI"),
       L2([], [], ls="", marker="o", ms=8, mfc="white", mec=PISCO_C, mew=2, label="PISCOp v3"),
       L2([], [], ls="", marker="s", ms=8, color=CHIRPS_C, label="CHIRPS v2"),
       L2([], [], ls="", marker="^", ms=8, color=V3_C, label="CHIRPS v3")]
ax.legend(handles=ley, loc="lower right", frameon=False, fontsize=9, title="Productos en el píxel de la estación",
          title_fontsize=9, alignment="left", handletextpad=0.4)
ax.set_xlabel("Lluvia media anual 2017–2025, mm", fontsize=9)
ax.set_ylabel("Altitud, m", fontsize=9)
ax.set_xlim(300, 1300)
ejes_coma(ax, "x")
ejes_coma(ax, "y")
ax.grid(color=GRID)
ax.tick_params(labelsize=9)
fig.savefig(OUT / "fig4_gradiente.png", bbox_inches="tight", pad_inches=0.05, transparent=True)
plt.close(fig)

# ---------- Fig. 5 · tablero de CHIRPS: varias métricas por estación, todas medidas ----------
# Cada columna es una métrica; el color mide qué tan bueno es el valor en esa métrica (más oscuro, mejor).
filas = [("2017–2025", c) for c in orden] + [("2001–2014", "H000503"), ("2001–2014", "H000635")]
mi = met.set_index(["producto", "escala", "periodo", "id"])
KGE_P = lambda v: (v + 0.2) / 1.2
SES_P = lambda v: 1 - min(abs(v), 40) / 40
F2 = lambda v: coma(v, 2)
FS = lambda v: coma(v, 0, signo=True) + "\u00a0%"
FP = lambda v: coma(100 * v) + "\u00a0%"
COLS5 = [  # (grupo, encabezado, producto, escala, métrica, puntaje 0..1, texto)
    ("Mensual · KGE", "v2", SAT, "mensual", "kge", KGE_P, F2),
    ("Mensual · KGE", "v3", V3, "mensual", "kge", KGE_P, F2),
    ("Mensual · sesgo", "v2", SAT, "mensual", "pbias_pct", SES_P, FS),
    ("Mensual · sesgo", "v3", V3, "mensual", "pbias_pct", SES_P, FS),
    ("Diario · días de lluvia detectados", "v2", DIA["v2"], "diaria", "pod", lambda v: v, FP),
    ("Diario · días de lluvia detectados", "v3 SAT", DIA["v3_sat"], "diaria", "pod", lambda v: v, FP),
    ("Diario · días de lluvia detectados", "v3 RNL", DIA["v3_rnl"], "diaria", "pod", lambda v: v, FP),
    ("Diario · falsas alarmas", "v2", DIA["v2"], "diaria", "far", lambda v: 1 - v, FP),
    ("Diario · falsas alarmas", "v3 SAT", DIA["v3_sat"], "diaria", "far", lambda v: 1 - v, FP),
    ("Diario · falsas alarmas", "v3 RNL", DIA["v3_rnl"], "diaria", "far", lambda v: 1 - v, FP),
]
fig, ax = plt.subplots(figsize=(6.4, 4.9), dpi=300)  # web: se lee a unos 670 px
for i, (per, sid) in enumerate(filas):
    for j, (_, _, pr, esc, m, punt, txt) in enumerate(COLS5):
        k = (pr, esc, per, sid)
        v = mi.loc[k, m] if k in mi.index else np.nan
        if pd.notna(v):
            q = float(np.clip(punt(v), 0, 1))
            ax.add_patch(plt.Rectangle((j - 0.47, i - 0.45), 0.94, 0.9, color=CMAP_SEQ(q), lw=0))
            ax.text(j, i, txt(v), ha="center", va="center", fontsize=8.5, family=MONO, color="white" if q > 0.55 else INK)
        else:
            ax.text(j, i, "s/d", ha="center", va="center", fontsize=8.5, color=INK6)
ax.set_xlim(-0.5, len(COLS5) - 0.5)
ax.set_ylim(len(filas) - 0.5, -0.5)
ax.axhline(len(orden) - 0.5, color=INK6, lw=0.8)
for x in (1.5, 3.5, 6.5):
    ax.axvline(x, color="white", lw=5)
ax.set_xticks(range(len(COLS5)), [c[1].replace(" ", "\n") for c in COLS5], fontsize=8.5)
G5 = {"Mensual · KGE": "Mensual\nKGE", "Mensual · sesgo": "Mensual\nsesgo",
      "Diario · días de lluvia detectados": "Diario\ndías de lluvia\ndetectados", "Diario · falsas alarmas": "Diario\nfalsas\nalarmas"}
grupos = {}
for j, c in enumerate(COLS5):
    grupos.setdefault(c[0], []).append(j)
for g, js in grupos.items():
    ax.annotate(G5.get(g, g), xy=(np.mean(js), -0.5), xycoords="data", xytext=(0, 27), textcoords="offset points",
                ha="center", va="bottom", fontsize=8.5, color=INK, linespacing=1.1)
etq = [f"{est.nombre[s]}{nota.get(s, '')}\n{coma(est.alt[s])} m" for _, s in filas]
ax.set_yticks(range(len(filas)), etq, fontsize=8.5, linespacing=1.05)
fig.canvas.draw()
x_izq = min(t.get_window_extent().x0 for t in ax.get_yticklabels()) / fig.bbox.width - 0.015
for y, t in (((len(orden) - 1) / 2, "2017–2025"), (len(orden) + 0.5, "2001–2014")):
    ax.text(x_izq, y, t, transform=mpl.transforms.blended_transform_factory(fig.transFigure, ax.transData),
            rotation=90, ha="right", va="center", fontsize=8.5, color=INK6)
ax.tick_params(length=0)
ax.xaxis.tick_top()
for sp in ax.spines.values():
    sp.set_visible(False)
fig.savefig(OUT / "fig5_tablero.png", bbox_inches="tight", pad_inches=0.05, transparent=True)
plt.close(fig)


# ---------- Fig. 9 · ¿cuánto mejora la corrección con estaciones? ----------
if cor_r is not None:
    ESC = [("sin estación (LOO)", "red", "Sin estación en el sitio:\nfactor de las otras\n4 estaciones"),
           ("sin estación (LOO)", "idw", "Sin estación en el sitio:\nfactor interpolado\npor distancia"),
           ("con estación (temporal)", "local_2017_2020", "Con estación en el sitio:\ncalibra 2017–2020,\nmide 2021–2025"),
           ("con estación (histórica)", "local_historico", "Con serie histórica:\ncalibra 2001–2014,\nmide 2017–2025")]
    # web: se lee a unos 670 px
    fig, axs = plt.subplots(1, 2, figsize=(6.6, 5.6), dpi=300, sharey=True, gridspec_kw={"wspace": 0.1})
    cr = cor_r.set_index(["escenario", "producto", "metodo"])
    BARRAS = [(SAT, "crudo", CHIRPS_C, 0.35, "CHIRPS v2 sin corregir"), (SAT, None, CHIRPS_C, 1, "CHIRPS v2 corregido"),
              (V3, "crudo", V3_C, 0.35, "CHIRPS v3 sin corregir"), (V3, None, V3_C, 1, "CHIRPS v3 corregido")]
    h = 0.19
    for ax, (col, titulo, d, xmax) in zip(axs, [("abs_pbias_medio", "Error de volumen\nsesgo medio sin signo, %\nmenos es mejor", 0, 25),
                                                ("kge_mediana", "Ajuste mensual\nKGE, mediana\nmás es mejor", 2, 1.08)]):
        for i, (esc, met_, _) in enumerate(ESC):
            for k, (prod, mt, colr, alfa, lab) in enumerate(BARRAS):
                key = (esc, prod, mt or met_)
                if key not in cr.index:
                    continue
                v = cr.loc[key, col]
                y = i + (k - 1.5) * h
                ax.barh(y, v, height=h * 0.92, color=colr, alpha=alfa, lw=0, label=lab if i == 0 else None)
                ax.text(v + xmax * 0.015, y, coma(v, d), fontsize=8.5, va="center", ha="left", color=INK, family=MONO)
        ax.set_title(titulo, fontsize=9, loc="left", color=INK, linespacing=1.15)
        ax.set_xlim(0, xmax)
        ax.grid(axis="x", color=GRID)
        ax.set_axisbelow(True)
        ax.tick_params(labelsize=8.5, length=0)
        ax.xaxis.set_major_locator(mpl.ticker.MultipleLocator(0.5 if col == "kge_mediana" else 10))
        ejes_coma(ax, "x", 1 if col == "kge_mediana" else 0)
    axs[0].set_yticks(range(len(ESC)), [e[2] for e in ESC], fontsize=8.5, linespacing=1.1)
    axs[0].set_ylim(len(ESC) - 0.5, -0.5)
    axs[0].legend(frameon=False, fontsize=8.5, loc="upper center", bbox_to_anchor=(1.05, -0.06), ncol=2, columnspacing=1.2)
    fig.savefig(OUT / "fig9_correccion.png", bbox_inches="tight", pad_inches=0.05, transparent=True)
    plt.close(fig)


# ---------- Fig. 6 · IGP frente a Huayao por tamaño de día ----------
fig, ax = plt.subplots(figsize=(6.4, 3.6), dpi=200)
cl = clase[clase.clase != "0,05–1"]
etq_c = list(dict.fromkeys(cl.clase))
x = np.arange(len(etq_c))
for k, (per, col) in enumerate((("2018–2021", "#b6bab2"), ("2022–2025", IGP_C))):
    v = cl[cl.periodo == per].set_index("clase").reindex(etq_c)
    ax.bar(x + (k - 0.5) * 0.36, 100 * v.razon, width=0.34, color=col, label=per)
    for xi, r, n in zip(x, v.razon, v.dias):
        ax.text(xi + (k - 0.5) * 0.36, 100 * r + 1.5, coma(100 * r), ha="center", fontsize=7.5, family=MONO, color=INK6)
ax.axhline(100, color=LINE3, lw=0.8, ls="--")
ax.set_xticks(x, [f"{e} mm" for e in etq_c])
ax.set_ylabel("IGP / Huayao, %")
ax.set_xlabel("Lluvia del día en Huayao")
ax.set_ylim(0, 115)
ax.grid(axis="y", color=GRID)
ax.legend(frameon=False, fontsize=8.5, loc="lower center", bbox_to_anchor=(0.5, 1.0), ncol=2)
ax.tick_params(labelsize=8.5)
fig.savefig(OUT / "fig6_igp_clases.png", bbox_inches="tight", pad_inches=0.05, transparent=True)
plt.close(fig)

if SERIES:
    # ---------- Fig. 7 · control de calidad de Cerro de Pasco ----------
    rev = cpj["anios_en_revision"]
    fig = plt.figure(figsize=(12.1, 3.9), dpi=200)
    gs = fig.add_gridspec(1, 2, width_ratios=[1.15, 1], wspace=0.25)
    a1, a2 = fig.add_subplot(gs[0]), fig.add_subplot(gs[1])
    ok = cca[cca.anio_completo & (cca.dias_ge1mm >= 30)]
    otras = ok[ok.id.isin(["111046", "111005", "112056"])].groupby("anio").frac_enteros.agg(["min", "max"])
    a1.fill_between(otras.index, 100 * otras["min"], 100 * otras["max"], color=GRID, lw=0, label="La Oroya, Jauja y Huayao (rango)")
    cpa = cca[(cca.id == CP) & (cca.dias_ge1mm >= 30)].set_index("anio")
    cols_p = [ALERTA if y in rev else SENAMHI_C for y in cpa.index]
    a1.plot(cpa.index, 100 * cpa.frac_enteros, color=SENAMHI_C, lw=1.2, zorder=2)
    a1.scatter(cpa.index, 100 * cpa.frac_enteros, c=cols_p, s=40, zorder=3, label="Cerro de Pasco")
    a1.axhline(50, color=INK6, lw=0.8, ls=":")
    a1.text(2025.2, 47, "umbral 50 %", fontsize=7.5, color=INK6, family=MONO, ha="right", va="top")
    a1.set_ylim(0, 100)
    a1.set_ylabel("% de días con ≥ 1 mm en valor entero")
    a1.set_xticks(range(2017, 2026))
    a1.grid(axis="y", color=GRID)
    a1.legend(frameon=False, fontsize=8, loc="upper left")
    d = dm[dm.id == CP].set_index("mes")
    a2.plot(d.acum_vecinas_mm, d.acum_est_mm, color=SENAMHI_C, lw=1.6, zorder=2)
    enr = d[d.index.year.isin(rev)]
    a2.scatter(enr.acum_vecinas_mm, enr.acum_est_mm, s=10, color=ALERTA, zorder=3, label="Meses de años en revisión")
    xl, yl = d.acum_vecinas_mm.max() * 1.05, d.acum_est_mm.max() * 1.08
    a2.plot([0, xl], [0, xl * cpj["razon_vecinas_anios_sin_marca"]], color=LINE3, lw=0.8, ls="--",
            label=f"Pendiente de los años sin marca ({coma(cpj['razon_vecinas_anios_sin_marca'], 2)})")
    a2.set_xlim(0, xl)
    a2.set_ylim(0, yl)
    a2.set_xlabel("Acumulado de Marcapomacocha y La Oroya (media), mm")
    a2.set_ylabel("Acumulado de Cerro de Pasco, mm")
    ejes_coma(a2, "x")
    ejes_coma(a2, "y")
    a2.grid(color=GRID)
    a2.legend(frameon=False, fontsize=8, loc="upper left")
    for a in (a1, a2):
        a.tick_params(labelsize=8.5)
    fig.savefig(OUT / "fig7_cerro_pasco.png", bbox_inches="tight", pad_inches=0.05, transparent=True)
    plt.close(fig)

if SERIES:
    # ---------- Fig. 8 · ¿con quién coincide el píxel? ----------
    fig, axs = plt.subplots(1, 2, figsize=(12.1, 3.7), dpi=200, gridspec_kw={"width_ratios": [1.6, 1], "wspace": 0.28})
    a1, a2 = axs
    prs = [p for p in [SAT, "PISCOp v3"] if p in set(coin_a.producto)]
    b0 = coin_a[coin_a.producto == prs[0]].set_index("anio")
    a1.plot(b0.index, b0.huayao_mm, color=SENAMHI_C, lw=2.2, marker="o", ms=4, label="Huayao · SENAMHI")
    a1.plot(b0.index, b0.igp_mm, color=IGP_C, lw=2.2, marker="o", ms=4, label="IGP · estación automática")
    for pr, col, mk in ((SAT, CHIRPS_C, "s"), ("PISCOp v3", PISCO_C, "o")):
        if pr in prs:
            b = coin_a[coin_a.producto == pr].set_index("anio")
            a1.plot(b.index, b.producto_mm, color=col, lw=1.4, ls="--", marker=mk, ms=3.5, label=f"{pr.split()[0]} en el mismo píxel")
    a1.axvspan(2021.5, 2025.5, color=SURF100, zorder=0)
    a1.set_xlim(2017.6, 2025.4)
    a1.set_ylabel("mm en los meses comunes")
    ejes_coma(a1, "y")
    a1.grid(axis="y", color=GRID)
    a1.legend(frameon=False, fontsize=8, loc="lower left", ncol=2)
    a1.set_ylim(0, None)
    x = np.arange(len(prs))
    c22 = coin[coin.periodo == "2022–2025"].set_index("producto").reindex(prs)
    a2.bar(x - 0.18, 100 * c22.razon_huayao, width=0.34, color=SENAMHI_C, label="frente a Huayao")
    a2.bar(x + 0.18, 100 * c22.razon_igp, width=0.34, color=IGP_C, label="frente al IGP")
    for xi, (rh, ri) in enumerate(zip(c22.razon_huayao, c22.razon_igp)):
        a2.text(xi - 0.18, 100 * rh + 2, coma(100 * rh), ha="center", fontsize=8, family=MONO, color=INK6)
        a2.text(xi + 0.18, 100 * ri + 2, coma(100 * ri), ha="center", fontsize=8, family=MONO, color=INK6)
    a2.axhline(100, color=LINE3, lw=0.8, ls="--")
    a2.set_xticks(x, [p.split()[0] for p in prs])
    a2.set_ylabel("Producto / estación, %, 2022–2025")
    a2.set_ylim(0, 165)
    a2.grid(axis="y", color=GRID)
    a2.legend(frameon=False, fontsize=8, loc="upper left", ncol=2)
    for a in axs:
        a.tick_params(labelsize=8.5)
    fig.savefig(OUT / "fig8_coincidencia.png", bbox_inches="tight", pad_inches=0.05, transparent=True)
    plt.close(fig)

print(json.dumps({k: v for k, v in cifras.items() if k != "estaciones"}, ensure_ascii=False, indent=1))
print({c: {k: v for k, v in e.items() if not k.startswith("clim")} for c, e in cifras["estaciones"].items()})
print("figuras ok")
