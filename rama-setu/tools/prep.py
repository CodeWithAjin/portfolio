"""Turn the raw tiles into the film's map assets, for both areas (detail = the shoals, wide = Palk Strait + Gulf of Mannar).

assets/<area>_height.bin   float32 metres, GW x GH, row 0 = north. Land from the area's terrain tiles; sea floor from the
                           wide (z9) bathymetry, which carries ETOPO1/GEBCO depths (the z11 tiles are flat 0 over water).
assets/<area>_albedo.jpg   graded Sentinel-2 cloudless land + depth-shaded sea (today's sea)
assets/<area>_water.png    today's water mask (roughness)
assets/meta.json           grids, mercator boxes (in z of each area's imagery), km sizes
usage (library root): .venv/bin/python -I <project>/tools/prep.py <project>
"""
import sys, os, json, math
import numpy as np
from PIL import Image
from scipy import ndimage

D = sys.argv[1]
RAW = os.path.join(D, 'raw'); OUT = os.path.join(D, 'assets'); os.makedirs(OUT, exist_ok=True)
Image.MAX_IMAGE_PIXELS = None
BB = json.load(open(os.path.join(RAW, 'bbox.json')))


def merc(lon, lat, z):
    n = 2 ** z * 256
    return (lon + 180) / 360 * n, (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n


def terrain(area):
    tm = BB[area]['terrain']; z = tm['z']
    t = np.asarray(Image.open(os.path.join(RAW, f'{area}_terrain_z{z}.png')).convert('RGB'), np.float64)
    return t[..., 0] * 256 + t[..., 1] + t[..., 2] / 256 - 32768, tm


def sample(h, tm, bbox, IW, IH):
    """sample a terrain mosaic onto an IW x IH grid covering bbox"""
    W, S, E, N = bbox; z = tm['z']
    x0, y0 = merc(W, N, z); x1, y1 = merc(E, S, z)
    ys = (np.arange(IH) + .5) / IH * (y1 - y0) + y0 - tm['ty0'] * 256 - .5
    xs = (np.arange(IW) + .5) / IW * (x1 - x0) + x0 - tm['tx0'] * 256 - .5
    X, Y = np.meshgrid(xs, ys)
    return ndimage.map_coordinates(h, [Y, X], order=1, mode='nearest').astype(np.float32)


hw, tmw = terrain('wide')
meta = {}
for area, grid_div in (('detail', 4), ('wide', 2)):
    bbox = BB[area]['bbox']; W, S, E, N = bbox
    s2 = BB[area]['s2']; z = s2['z']
    x0, y0 = merc(W, N, z); x1, y1 = merc(E, S, z)
    img = Image.open(os.path.join(RAW, f'{area}_s2_z{z}.jpg')).convert('RGB')
    img = img.crop((int(x0 - s2['tx0'] * 256), int(y0 - s2['ty0'] * 256), int(x1 - s2['tx0'] * 256), int(y1 - s2['ty0'] * 256)))
    IW, IH = img.size
    hl, tml = terrain(area)
    land_h = sample(hl, tml, bbox, IW, IH)                 # land heights at this area's best zoom
    bath = ndimage.gaussian_filter(sample(hw, tmw, bbox, IW, IH), 2.0 if area == 'detail' else .8)   # sea floor (z9)
    a = np.asarray(img, np.float32) / 255
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    lum = .3 * r + .59 * g + .11 * b
    watery = (b > r + .015) & (lum < .45)
    land = (land_h > 1.0) & ~(watery & (land_h < 4))
    land = ndimage.binary_opening(land, iterations=1)
    water = ~land
    # heights: land >= 1 m (terrain), sea <= -0.5 m (bathymetry)
    h = np.where(land, np.maximum(land_h, 1.0), np.minimum(bath, -0.5)).astype(np.float32)
    dist_land = ndimage.distance_transform_edt(water)

    lin = a ** 2.2
    L = lin.copy()
    l = (L * [.2126, .7152, .0722]).sum(-1, keepdims=True)
    L = l + (L - l) * .82
    L = L * np.array([1.06, 1.0, .88])
    L = np.clip(L * .9, 0, 1) ** 1.12 * 1.08
    depth = np.clip(-h, 0, 200)
    km_px = 40075.016 * math.cos(math.radians((S + N) / 2)) / (2 ** z * 256)
    sh = np.exp(-depth / 8.0)
    sh = np.maximum(sh, np.exp(-dist_land * km_px / .35) * .6)
    deep = np.array([.008, .030, .066]); mid = np.array([.014, .055, .095]); teal = np.array([.03, .17, .19])
    dd = np.clip(depth / 90, 0, 1)[..., None]
    sea = mid * (1 - dd) + deep * dd
    s2sea = lin * np.array([.55, .95, 1.0])
    shallow = .5 * teal + .5 * s2sea * 1.15
    sea = sea * (1 - sh[..., None] * .88) + shallow * (sh[..., None] * .88)
    wm = ndimage.gaussian_filter(water.astype(np.float32), 1.0)[..., None]
    alb = L * (1 - wm) + sea * wm
    Image.fromarray((np.clip(alb, 0, 1) ** (1 / 2.2) * 255 + .5).astype(np.uint8)).save(os.path.join(OUT, f'{area}_albedo.jpg'), quality=93)
    Image.fromarray((wm[..., 0] * 255).astype(np.uint8)).resize((IW // 2, IH // 2), Image.LANCZOS).save(os.path.join(OUT, f'{area}_water.png'))
    GW, GH = IW // grid_div, IH // grid_div
    hg = np.asarray(Image.fromarray(h).resize((GW, GH), Image.BILINEAR), np.float32)
    hg.astype('<f4').tofile(os.path.join(OUT, f'{area}_height.bin'))
    meta[area] = {'GW': GW, 'GH': GH, 'IW': IW, 'IH': IH, 'bbox': bbox, 'z': z, 'merc': [x0, y0, x1, y1], 'km_px': km_px,
                  'width_km': IW * km_px, 'height_km': IH * km_px, 'hmax': float(h.max()), 'hmin': float(h.min())}
    print(area, meta[area])
json.dump(meta, open(os.path.join(OUT, 'meta.json'), 'w'), indent=1)
