"""Tło = jasny obszar połączony z brzegiem obrazu (oczy i refleksy w środku postaci zostają); tło wypełnione kolorem
najbliższego piksela postaci. wypelnij.py <we.png> <wy.png> [x_ciecia]"""
import sys
import numpy as np
from PIL import Image
from scipy import ndimage
a = np.asarray(Image.open(sys.argv[1]).convert("RGB"))
bg = np.median(a[:200, :200].reshape(-1, 3), 0)
jasne = np.abs(a.astype(int) - bg).sum(2) < 60
if len(sys.argv) > 3:                                   # pionowa linia na arkuszu – za nią wszystko tło
    jasne[:, int(sys.argv[3]):] = True
lab, _ = ndimage.label(jasne)
brzeg = np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))
tlo = np.isin(lab, brzeg[brzeg > 0])
tlo = ndimage.binary_dilation(tlo, iterations=4)        # jasna obwódka na krawędzi sylwetki też do tła
_, (iy, ix) = ndimage.distance_transform_edt(tlo, return_indices=True)
Image.fromarray(a[iy, ix]).save(sys.argv[2])
lab, n = ndimage.label(~tlo)                            # obrys = największa spójna część (bez linii na arkuszu)
post = lab == 1 + int(np.argmax(ndimage.sum(~tlo, lab, range(1, n + 1))))
ys, xs = np.where(post)
import json
print("@@", json.dumps({"x0": int(xs.min()), "x1": int(xs.max()), "y0": int(ys.min()), "y1": int(ys.max()), "W": a.shape[1], "H": a.shape[0]}))
