import sys,math,json,requests,concurrent.futures,hashlib
from pathlib import Path
from shapely.geometry import shape,box
from shapely.ops import unary_union
sys.path.insert(0,str(Path(__file__).resolve().parent));from descargar_fuentes import get
B=Path(__file__).resolve().parents[2] / 'datos' / 'crudos'  # <repo>/datos/crudos
g=unary_union([shape(f['geometry']) for f in json.loads((B/'ana_hidrografia/mantaro_ana_paginado.geojson').read_text())['features']]);items=[]
for lat in range(math.floor(g.bounds[1]),math.ceil(g.bounds[3])):
 for lon in range(math.floor(g.bounds[0]),math.ceil(g.bounds[2])):
  if not g.intersects(box(lon,lat,lon+1,lat+1)):continue
  stem=f'Copernicus_DSM_COG_10_S{abs(lat):02}_00_W{abs(lon):03}_00_DEM';url=f'https://copernicus-dem-30m.s3.amazonaws.com/{stem}/{stem}.tif'
  items.append([f'dem/tiles/{stem}.tif',url,'Copernicus DEM License (GLO-30), uso comercial con atribución'])
(B/'dem/tiles_solicitados.json').write_text(json.dumps(items,indent=2))
with concurrent.futures.ThreadPoolExecutor(max_workers=5) as ex:
 for x in ex.map(get,items):print(x,flush=True)
if not all((B/x[0]).is_file() for x in items):raise SystemExit('No se recorta: faltan teselas')
import rasterio,numpy as np
from rasterio.merge import merge
from rasterio.mask import mask
from rasterio.io import MemoryFile
from shapely.geometry import mapping
srcs=[rasterio.open(B/x[0]) for x in items]
a,t=merge(srcs,bounds=g.bounds,nodata=-9999)
p=srcs[0].profile.copy();p.update(height=a.shape[1],width=a.shape[2],transform=t,nodata=-9999,compress='deflate',tiled=True,blockxsize=256,blockysize=256)
with MemoryFile() as mem:
 with mem.open(**p) as ds:ds.write(a)
 with mem.open() as ds:clipped,trans=mask(ds,[mapping(g)],crop=True,nodata=-9999)
p.update(height=clipped.shape[1],width=clipped.shape[2],transform=trans)
out=B/'dem/copernicus_glo30_mantaro.tif'
with rasterio.open(out,'w',**p) as ds:
 ds.write(clipped);ds.update_tags(SOURCE='Copernicus DEM GLO-30 public AWS mirror',VERTICAL_DATUM='EGM2008',UNITS='m',BOUNDARY='ANA Pfafstetter 4996',NOTICE='DSM; recorte sin sombreado ni analisis pluviometrico')
print('DEM_OK',out,out.stat().st_size,clipped.shape,flush=True)
for s in srcs:s.close()
