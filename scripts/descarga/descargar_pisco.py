"""Descarga PISCOp v3 mensual (Gutierrez y Lavado-Casimiro 2026, GPL 3.0+) y comprueba el SHA-256 de 2026-10-28.

Uso: python scripts/descarga/descargar_pisco.py      (deja datos/crudos/pisco/PISCOp_m.nc; lo usan p4 y p6)
"""
import hashlib
import json
from pathlib import Path

import requests

RAIZ = Path(__file__).resolve().parents[2]
e = next(x for x in json.loads((RAIZ / "datos" / "FUENTES.json").read_text()) if x["ruta"] == "pisco/PISCOp_m.nc")
destino = RAIZ / "datos" / "crudos" / e["ruta"]
destino.parent.mkdir(parents=True, exist_ok=True)
h = hashlib.sha256()
with requests.get(e["url_o_asset"], headers={"User-Agent": "myt-casos/1.0"}, stream=True, timeout=(15, 300)) as r:
    r.raise_for_status()
    with open(destino, "wb") as f:
        for trozo in r.iter_content(1 << 20):
            f.write(trozo)
            h.update(trozo)
print(destino, "SHA-256 coincide" if h.hexdigest() == e["sha256"] else "SHA-256 distinto: el depósito cambió desde 2026-10-28")
