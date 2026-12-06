"""Descubre recursos publicados, sin login. Preparado; no ejecutado."""
from pathlib import Path
from urllib.parse import urljoin,urlparse
import requests,json,hashlib
from datetime import datetime,timezone
from bs4 import BeautifulSoup
base='https://www.datosabiertos.gob.pe/dataset/estaci%C3%B3n-meteorol%C3%B3gica-autom%C3%A1tica-para-variables-atmosf%C3%A9ricas-de-lamar-jun%C3%ADn-per%C3%BA-instituto'
root=Path(__file__).resolve().parents[2] / 'datos' / 'crudos'/'igp'  # <repo>/datos/crudos/igp
root.mkdir(parents=True,exist_ok=True)
r=requests.get(base,timeout=60);r.raise_for_status();s=BeautifulSoup(r.content,'html.parser');seen=set()
for a in s.select('a[href]'):
 u=urljoin(base,a['href']);suffix=Path(urlparse(u).path).suffix.lower()
 if suffix not in ['.csv','.xlsx','.docx'] or u in seen:continue
 seen.add(u);z=requests.get(u,timeout=180);z.raise_for_status();p=root/Path(urlparse(u).path).name;p.write_bytes(z.content)
 meta=dict(ruta=str(p.relative_to(root.parent)),url_o_asset=u,fecha_descarga=datetime.now(timezone.utc).isoformat(),sha256=hashlib.sha256(z.content).hexdigest(),bytes=len(z.content),licencia='ODC-By, según ficha oficial; verificar versión',cita_sugerida='IGP / LAMAR, EMA Observatorio de Huancayo; '+base)
 Path(str(p)+'.source.json').write_text(json.dumps(meta,ensure_ascii=False,indent=2));print(p)
if not seen:raise RuntimeError('No se encontraron enlaces directos: abrir los recursos del portal manualmente; no se descargó nada')
