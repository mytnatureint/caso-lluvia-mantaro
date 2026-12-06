import requests,json,hashlib
from pathlib import Path
from datetime import datetime,timezone
B=Path(__file__).resolve().parents[2] / 'datos' / 'crudos'  # <repo>/datos/crudos
def download(layer,name,where='1=1',spatial=False,pagesize=100):
 meta=requests.get(layer,params={'f':'json'},timeout=35).json()
 if 'error' in meta:raise ValueError(meta)
 q={'where':where,'f':'json'}
 if spatial:q.update(geometry='-76.655,-13.543,-73.919,-10.564',geometryType='esriGeometryEnvelope',inSR=4326,spatialRel='esriSpatialRelIntersects')
 count=requests.get(layer+'/query',params={**q,'returnCountOnly':'true'},timeout=35).json()
 if 'count' not in count:raise ValueError(count)
 n=count['count'];features=[];urls=[]
 for offset in range(0,n,pagesize):
  p={**q,'outFields':'*','returnGeometry':'true','outSR':4326,'f':'geojson','resultOffset':offset,'resultRecordCount':pagesize,'orderByFields':(meta.get('objectIdField') or next(x['name'] for x in meta['fields'] if x['type']=='esriFieldTypeOID'))+' ASC'}
  r=requests.get(layer+'/query',params=p,timeout=50);r.raise_for_status();d=r.json()
  if d.get('type')!='FeatureCollection':raise ValueError(d)
  page=B/f'{name}_pages/{offset:06}.geojson';page.parent.mkdir(exist_ok=True,parents=True);page.write_bytes(r.content)
  write_source(page,r.url)
  features+=d['features'];urls.append(r.url)
 if len(features)!=n:raise ValueError(('Pagination incomplete',len(features),n))
 p=B/(name+'.geojson');p.write_text(json.dumps({'type':'FeatureCollection','features':features},ensure_ascii=False));write_source(p,urls or layer)
 print(name,n,flush=True)
 return features

def write_source(p,url):
 data=p.read_bytes();Path(str(p)+'.source.json').write_text(json.dumps(dict(ruta=str(p.relative_to(B)),url_o_asset=url,fecha_descarga=datetime.now(timezone.utc).isoformat(),sha256=hashlib.sha256(data).hexdigest(),bytes=len(data),licencia='NO ENCONTRADO; servicio público oficial, no equivale a licencia abierta',cita_sugerida='ANA / IGN, IDEP; '+str(url)),ensure_ascii=False,indent=2))
if __name__=='__main__':
 specs=[('https://services1.arcgis.com/RTK5Unh1Z71JKIiR/ArcGIS/rest/services/R%C3%ADos/FeatureServer/2','ana_hidrografia/rios_ana_4996_paginado',"CODIGO_UH = '4996'",False),('https://geosenace.senace.gob.pe/arcgis/rest/services/EVA_SERVER/Limite_distrital_2025/MapServer/98','limites/distritos_inei_senace_bbox','1=1',True),('https://www.idep.gob.pe/geoportal/rest/services/INSTITUCIONALES/ANA_WMS/FeatureServer/7','ana_hidrografia/mantaro_ana_paginado',"CODIGO = '4996'",False),('https://www.idep.gob.pe/geoportal/rest/services/INSTITUCIONALES/ANA_WMS/FeatureServer/8','ana_hidrografia/subcuencas_ana_paginado',"NIVEL4 = '4996'",False),('https://www.idep.gob.pe/geoportal/rest/services/INSTITUCIONALES/ANA_WMS/FeatureServer/4','ana_hidrografia/estaciones_ana_bbox','1=1',True)]
 for spec in specs:
  try:download(*spec)
  except Exception as e:print('ERROR',spec,str(e),flush=True)
