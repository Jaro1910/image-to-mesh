"""Karta 5: wycinki referencji per część. bbox części (metry, czesci.json) -> prostokąt na obrazie przodu (i tyłu);
postać wypełnia swój obrys na obrazie. Poza obrysem części (rzut jej siatki) obraz jest wybielany – ręka nie dostaje
sukienki w kadrze. Wycinek: margines 4 %, kwadrat na białym tle w rozmiarze źródła (powiększenie robi
wyostrz.py – RealESRGAN x4; przy --rozmiar > 0 zamiast tego Lanczos + wyostrzenie PIL).
    python wycinki.py <katalog_czesci> przod.png [tyl.png] [--rozmiar 1024]
Zapis: <katalog>/<czesc>_przod.png, <czesc>_tyl.png. Dla całego modelu (bez części): --caly -> <katalog>/caly_przod.png."""
import argparse
import json
import sys

import numpy as np
import trimesh
from PIL import Image, ImageDraw, ImageFilter

p = argparse.ArgumentParser()
p.add_argument("katalog")
p.add_argument("przod")
p.add_argument("tyl", nargs="?")
p.add_argument("--rozmiar", type=int, default=0, help="0 = rozmiar źródła (do RealESRGAN); >0 = Lanczos + wyostrzenie PIL")
p.add_argument("--caly", action="store_true", help="bez cięcia: tylko wyostrzony obraz przodu jako caly_przod.png")
a = p.parse_args()


def obrys(im):
    arr = np.asarray(im.convert("RGB")).astype(int)
    tlo = np.median(np.concatenate([arr[:8].reshape(-1, 3), arr[-8:].reshape(-1, 3)]), axis=0)
    m = np.abs(arr - tlo).max(axis=2) > 28
    ys, xs = np.where(m)
    return (xs.min(), ys.min(), xs.max(), ys.max()) if len(xs) else (0, 0, im.width - 1, im.height - 1)


def kwadrat(g, rozmiar):
    s = max(g.size)
    k = Image.new("RGB", (s, s), (255, 255, 255))
    k.paste(g, ((s - g.width) // 2, (s - g.height) // 2))
    if not rozmiar:
        return k
    k = k.resize((rozmiar, rozmiar), Image.LANCZOS)
    return k.filter(ImageFilter.UnsharpMask(radius=2, percent=120, threshold=2))     # wyostrzenie po powiększeniu


if a.caly:
    im = Image.open(a.przod).convert("RGB")
    x0, y0, x1, y1 = obrys(im)
    mx, my = int(0.04 * (x1 - x0)), int(0.04 * (y1 - y0))
    kwadrat(im.crop((max(0, x0 - mx), max(0, y0 - my), min(im.width, x1 + mx), min(im.height, y1 + my))), a.rozmiar).save(f"{a.katalog}/caly_przod.png")
    print("@@ " + json.dumps({"caly": True}))
    sys.exit()

cz = json.load(open(f"{a.katalog}/czesci.json"))
caly = cz.pop("_caly")
zrobione = []


def maska_czesci(c, im, x0, y0, W, H, lustro):
    """Obrys części na obrazie: rzut trójkątów siatki części (ortogonalny, jak arkusz) na prostokąt obrysu postaci."""
    m = trimesh.load(f"{a.katalog}/{c}.glb", force="mesh", process=False)
    v = np.asarray(m.vertices)                     # glTF: Y do góry; bbox (czesci.json) jest w układzie Blendera (Z do góry)
    wys = v[:, 1]
    fx = (v[:, 0] - caly["min"][0]) / (caly["max"][0] - caly["min"][0])
    if lustro:
        fx = 1 - fx
    px = x0 + fx * W
    py = y0 + (caly["max"][2] - wys) / (caly["max"][2] - caly["min"][2]) * H
    maska = Image.new("L", im.size, 0)
    d = ImageDraw.Draw(maska)
    for f in np.asarray(m.faces):
        d.polygon([(px[i], py[i]) for i in f], fill=255)
    return maska.filter(ImageFilter.MaxFilter(9))          # rozszerzenie o kilka px – brzeg części zostaje w kadrze
for nazwa_obr, plik, lustro in (("przod", a.przod, False), ("tyl", a.tyl, True)):
    if not plik:
        continue
    im = Image.open(plik).convert("RGB")
    x0, y0, x1, y1 = obrys(im)
    W, H = x1 - x0, y1 - y0
    for c, d in cz.items():
        # x siatki: +X = lewa strona postaci = prawa strona obrazu z przodu; z tyłu odwrotnie. z siatki: góra obrazu = max z
        fx0 = (d["min"][0] - caly["min"][0]) / (caly["max"][0] - caly["min"][0])
        fx1 = (d["max"][0] - caly["min"][0]) / (caly["max"][0] - caly["min"][0])
        if lustro:
            fx0, fx1 = 1 - fx1, 1 - fx0
        fz0 = (caly["max"][2] - d["max"][2]) / (caly["max"][2] - caly["min"][2])
        fz1 = (caly["max"][2] - d["min"][2]) / (caly["max"][2] - caly["min"][2])
        szer, wys = (fx1 - fx0) * W, (fz1 - fz0) * H
        mx, my = max(0.04 * W, 0.25 * szer, 12), max(0.03 * H, 0.25 * wys, 12)   # małe części (dłonie): margines z ich rozmiaru
        box = tuple(int(v) for v in (max(0, x0 + fx0 * W - mx), max(0, y0 + fz0 * H - my), min(im.width, x0 + fx1 * W + mx), min(im.height, y0 + fz1 * H + my)))
        maska = maska_czesci(c, im, x0, y0, W, H, lustro)
        tylko_czesc = Image.composite(im, Image.new("RGB", im.size, (255, 255, 255)), maska)   # poza obrysem części – białe tło
        kwadrat(tylko_czesc.crop(box), a.rozmiar).save(f"{a.katalog}/{c}_{nazwa_obr}.png")
        zrobione.append(f"{c}_{nazwa_obr}")
print("@@ " + json.dumps({"wycinki": zrobione}))
