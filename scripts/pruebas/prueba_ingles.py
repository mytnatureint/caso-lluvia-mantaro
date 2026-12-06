"""Abre un explorador estático con ?lang=en, recorre pestañas y controles, y busca textos en español visibles.

Uso: python prueba_ingles.py <app.html> [<app.html> ...]
Revisa document.lang, el título, el texto visible (innerText), los aria-label, title y alt, y el texto de los tooltips
(al pasar el cursor por el mapa). Falla (código 1) si encuentra números con coma decimal o espacio de miles, o palabras de la lista ES que no están en la lista de
nombres propios y citas permitidos. También abre la app sin parámetro y comprueba que sigue en español.
"""
import re
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

# palabras funcionales y términos frecuentes del español que no existen en inglés
ES = r"\b(el|la|los|las|del|al|con|sin|para|por|que|una|uno|unos|unas|más|menos|entre|cada|desde|hasta|según|como|cuando|donde|también|sobre|río|ríos|presa|presas|cuenca|estación|estaciones|lluvia|caudal|barrera|barreras|derechos|concesión|concesiones|mapa|tramo|tramos|año|años|mes|meses|días|día|clic|quitar|poner|fuera|existente|existentes|definitivas|todos|todas|sesgo|píxel|píxeles|altitud|corrección|fuentes|método|escenario|aislado|conectado|salida|hábitat|alcance|ninguna|ninguno|ver|hoy|igual|cambia|cambio)\b"
PERMITIDO = [  # nombres propios, instituciones y citas que quedan en español
    r"Información recopilada y trabajada por el Servicio Nacional de Meteorología e Hidrología del Perú\. El uso que se le da a esta información es de mi \(nuestra\) entera responsabilidad\.",
    r"Servicio Nacional de Meteorología e Hidrología", r"Río Marañón", r"Río Huallaga", r"Cerro de Pasco", r"La Oroya",
    r"Presa sin nombre", r"Chadín", r"Tingo María", r"Marañón", r"Huallaga", r"Belo Horizonte", r"Daniel Palacios",
    r"8 de Agosto", r"Santa Lorenza", r"Centauro", r"Tingo I, II y III", r"Cativen I y II", r"Alto Biavo", r"Pías",
    r"Folia Amazónica", r"Ministerio de Energía y Minas", r"Autoridad Nacional del Agua", r"«[^»]*»",  # títulos citados
    r"Introducing riverconn[^.]*", r"Revista [A-Z][^,.]*", r"Universidad [^,.]*",
    r"La Atarjea", r"La Pampa", r"San Mateo", r"Santa Eulalia", r"Casapalca", r"Matucana", r"Chosica", r"Chaclacayo",
    r"Bahuaja-Sonene", r"Madre de Dios", r"MapBiomas Peru",  # nombres de los casos 1 y 2 (lista común con su sesión)
    r"\b\d{1,4},\d,[A-Z0-9][A-Z0-9-]*\b",  # códigos de punto de OEFA («256,3,P5-A»), caso 1
    r"\bet al\.", r"C\.H\. [A-ZÁÉÍÓÚÑ0-9 .\-]+", r"\bCH [A-ZÁÉÍÓÚÑ0-9 .\-]+",  # citas y nombres de centrales del MINEM en mayúsculas
]


def limpio(t):
    for p in PERMITIDO:
        t = re.sub(p, " ", t)
    return t


def revisar(pg):
    textos = [pg.evaluate("document.body.innerText")]
    textos += pg.eval_on_selector_all("[aria-label],[title],[alt],title", "els=>els.map(e=>[e.getAttribute('aria-label'),e.getAttribute('title'),e.getAttribute('alt'),e.tagName==='TITLE'?e.textContent:''].filter(Boolean).join(' | '))")
    hall = set()
    for t in textos:
        for linea in limpio(t or "").split("\n"):
            m = re.findall(ES, linea, flags=re.I)
            if m:
                hall.add(linea.strip()[:140])
    for t in textos[:1]:
        for linea in limpio(t or "").split("\n"):
            if re.search(r"\d,\d{1,2}(?!\d)|\d\u202f\d|\d \d{3}(?!\d)", linea):
                hall.add("[número en formato español] " + linea.strip()[:140])
    return hall


def main():
    malos = 0
    with sync_playwright() as p:
        b = p.chromium.launch()
        for f in sys.argv[1:]:
            u = Path(f).resolve().as_uri()
            pg = b.new_page(viewport={"width": 1440, "height": 900}); err = []
            pg.on("pageerror", lambda e: err.append(str(e))); pg.on("console", lambda m: m.type == "error" and err.append(m.text))
            pg.goto(u + "?lang=en"); time.sleep(1.5)
            lang, titulo = pg.evaluate("document.documentElement.lang"), pg.title()
            hall = revisar(pg)
            n = pg.locator(".tabs button").count()
            for i in range(n):
                pg.locator(".tabs button").nth(i).click(); time.sleep(0.4); hall |= revisar(pg)
            for sel in ("input[type=radio]", "input[type=checkbox]"):
                for i in range(min(pg.locator(sel).count(), 12)):
                    el = pg.locator(sel).nth(i)
                    if el.is_visible() or pg.locator(f"label[for='{el.get_attribute('id')}']").count():
                        try:
                            (pg.locator(f"label[for='{el.get_attribute('id')}']").first if el.get_attribute("id") else el).click(timeout=1500)
                        except Exception:
                            pass
                        time.sleep(0.3); hall |= revisar(pg)
            # tooltips: pasar el cursor por una grilla de puntos del mapa
            if pg.locator(".tabs button").count():
                pg.locator(".tabs button").first.click(); time.sleep(0.4)
            cv = pg.locator("canvas").first; bb = cv.bounding_box()
            if bb:
                for fx in (0.2, 0.35, 0.5, 0.65, 0.8):
                    for fy in (0.2, 0.4, 0.6, 0.8):
                        pg.mouse.move(bb["x"] + bb["width"] * fx, bb["y"] + bb["height"] * fy); time.sleep(0.15)
                        tip = pg.evaluate("(()=>{const t=document.getElementById('tip');return t&&!t.hidden?t.textContent:''})()")
                        for linea in limpio(tip).split("\n"):
                            if re.findall(ES, linea, flags=re.I):
                                hall.add("[tooltip] " + linea.strip()[:140])
            ok = lang == "en" and not hall and not err
            malos += not ok
            print(f"== {Path(f).name} ?lang=en · lang={lang} · título: {titulo} · {'BIEN' if ok else 'REVISAR'}")
            for h in sorted(hall):
                print("   español:", h)
            for e in err:
                print("   error JS:", e)
            pg.close()
            # sin parámetro: sigue en español
            pg = b.new_page(viewport={"width": 1440, "height": 900}); pg.goto(u); time.sleep(1)
            es = pg.evaluate("document.documentElement.lang"); txt = pg.evaluate("document.body.innerText")
            sigue = "en español" if re.search(r"\b(del|con|para)\b", txt) else "NO PARECE ESPAÑOL"
            print(f"   sin parámetro: lang={es} · {sigue}")
            pg.close()
        b.close()
    sys.exit(1 if malos else 0)


main()
