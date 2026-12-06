"""Arma un explorador de un solo archivo: reemplaza __DATOS__ de la plantilla por el JSON de datos.

Uso: python scripts/ensamblar_explorador.py <plantilla.html> <datos.json> <salida.html>
"""
import sys
from pathlib import Path

plantilla, datos, salida = (Path(x) for x in sys.argv[1:4])
html = plantilla.read_text(encoding="utf-8")
assert html.count("__DATOS__") == 1, "la plantilla debe tener un solo __DATOS__"
salida.write_text(html.replace("__DATOS__", datos.read_text(encoding="utf-8").strip()), encoding="utf-8")
print(salida)
