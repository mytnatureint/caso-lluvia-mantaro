import requests,json,hashlib,concurrent.futures
from pathlib import Path
from datetime import datetime,timezone
B=Path(__file__).resolve().parents[2] / 'datos' / 'crudos'  # <repo>/datos/crudos
def get(item):
 name,url,*lic=item;p=B/name
 try:
  r=requests.get(url,timeout=35);r.raise_for_status(); p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(r.content)
  d=dict(ruta=name,url_o_asset=url,fecha_descarga=datetime.now(timezone.utc).isoformat(),sha256=hashlib.sha256(r.content).hexdigest(),bytes=len(r.content),licencia=lic[0] if lic else 'NO ENCONTRADO; evidencia de fuente pública',cita_sugerida=url)
  Path(str(p)+'.source.json').write_text(json.dumps(d,ensure_ascii=False,indent=2));return name,len(r.content)
 except Exception as e:return name,str(e)
