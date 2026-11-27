"""Bake the low dawn sun's terrain shadows into textures (no shadow maps at render time: nothing shimmers in flight).
Sun from the east-north-east (azimuth 75 deg), 20 deg high; heights exaggerated like the page (land x3, metres / 1000 * EX).
assets/<area>_shadow.png (2x the height grid)
usage (library root): .venv/bin/python -I <project>/tools/bake.py <project>
"""
import sys, os, json, math
import numpy as np
from PIL import Image
from scipy import ndimage
D = sys.argv[1]; A = os.path.join(D, 'assets')
EX = 3.0
AZ, EL = math.radians(75), math.radians(20)
dx, dz = math.sin(AZ), -math.cos(AZ)             # unit step toward the sun (x east, z south)
TAN = math.tan(EL)
M = json.load(open(os.path.join(A, 'meta.json')))
for area, reach in (('detail', 30.0), ('wide', 80.0)):
    m = M[area]; GW, GH = m['GW'], m['GH']
    h = np.fromfile(os.path.join(A, f'{area}_height.bin'), '<f4').reshape(GH, GW)
    y = ndimage.zoom(np.maximum(h, 0) / 1000 * EX, 2, order=1)
    H, Wd = y.shape
    kx = m['width_km'] / (Wd - 1); kz = m['height_km'] / (H - 1)
    step = min(kx, kz) * .75
    R, C = np.mgrid[0:H, 0:Wd].astype(np.float32)
    occ = np.zeros_like(y); d = step
    while d < reach:
        hs = ndimage.map_coordinates(y, [R + dz * d / kz, C + dx * d / kx], order=1, mode='nearest')
        occ = np.maximum(occ, (hs - (y + d * TAN)) / (.02 + d * .04))
        d += step * (1 + d / 25)
    lit = np.clip(1 - occ, 0, 1); lit = lit * lit * (3 - 2 * lit)
    Image.fromarray((lit * 255 + .5).astype(np.uint8)).save(os.path.join(A, f'{area}_shadow.png'))
    print(area, Wd, H, 'shadowed', round(float((lit < .5).mean()), 4))
