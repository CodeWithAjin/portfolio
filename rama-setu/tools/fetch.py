"""Fetch public map data for Rama Setu / Adam's Bridge.

- Elevation + bathymetry: AWS Terrain Tiles (Mapzen/Tilezen "terrarium" PNG; SRTM, GMTED, ETOPO1, GEBCO).
- Imagery: EOX Sentinel-2 cloudless 2016 (layer s2cloudless_3857, CC BY 4.0).
Two areas: 'detail' (the shoals, Rameswaram to Mannar) and 'wide' (Palk Strait + Gulf of Mannar).
usage (library root): .venv/bin/python -I <project>/tools/fetch.py <project>
Writes raw/<area>_terrain_z*.png, raw/<area>_s2_z*.jpg, raw/bbox.json, raw/manifest.jsonl
"""
import sys, os, io, json, math, time, datetime, urllib.request
from concurrent.futures import ThreadPoolExecutor
from PIL import Image

D = sys.argv[1]
RAW = os.path.join(D, 'raw'); os.makedirs(RAW, exist_ok=True)
AREAS = {'detail': {'bbox': [79.10, 8.85, 80.15, 9.45], 'zt': 11, 'zi': 12},
         'wide':   {'bbox': [77.60, 7.30, 81.90, 11.20], 'zt': 9, 'zi': 9}}
UA = {'User-Agent': 'map-film-tools/1.0'}
LOG = open(os.path.join(RAW, 'manifest.jsonl'), 'a')


def tile_xy(lon, lat, z):
    n = 2 ** z
    return (lon + 180) / 360 * n, (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n


def get(url):
    for k in range(5):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r:
                b = r.read()
            LOG.write(json.dumps({'url': url, 'bytes': len(b), 'date': datetime.date.today().isoformat()}) + '\n')
            return b
        except Exception:
            if k == 4:
                raise
            time.sleep(2 + 3 * k)


def mosaic(name, bbox, tmpl, z, ext):
    W, S, E, N = bbox
    dst = os.path.join(RAW, f'{name}_z{z}.{ext}')
    x0, y0 = tile_xy(W, N, z); x1, y1 = tile_xy(E, S, z)
    tx0, ty0, tx1, ty1 = int(x0), int(y0), int(x1), int(y1)
    meta = {'z': z, 'tx0': tx0, 'ty0': ty0, 'tx1': tx1, 'ty1': ty1}
    if not os.path.exists(dst):
        jobs = [(x, y) for y in range(ty0, ty1 + 1) for x in range(tx0, tx1 + 1)]
        im = Image.new('RGB', ((tx1 - tx0 + 1) * 256, (ty1 - ty0 + 1) * 256))
        with ThreadPoolExecutor(8) as ex:
            for (x, y), b in ex.map(lambda j: (j, get(tmpl.format(z=z, x=j[0], y=j[1]))), jobs):
                im.paste(Image.open(io.BytesIO(b)).convert('RGB'), ((x - tx0) * 256, (y - ty0) * 256))
        im.save(dst, quality=95) if ext == 'jpg' else im.save(dst)
    print(name, meta, len(range(tx0, tx1 + 1)) * len(range(ty0, ty1 + 1)), 'tiles')
    return meta


out = {}
for a, A in AREAS.items():
    out[a] = {'bbox': A['bbox'],
              'terrain': mosaic(f'{a}_terrain', A['bbox'], 'https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png', A['zt'], 'png'),
              's2': mosaic(f'{a}_s2', A['bbox'], 'https://tiles.maps.eox.at/wmts/1.0.0/s2cloudless_3857/default/g/{z}/{y}/{x}.jpg', A['zi'], 'jpg')}
json.dump(out, open(os.path.join(RAW, 'bbox.json'), 'w'), indent=1)
