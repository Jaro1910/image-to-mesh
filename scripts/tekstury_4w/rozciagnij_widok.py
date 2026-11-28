"""Dosunięcie krawędzi grafiki widoku do krawędzi sylwetki bryły (autor 1.11.2026): maska bryły, każdy punkt obrysu grafiki
przesunięty do najbliższego punktu obrysu bryły, ale tylko gdy to najwyżej MAKS px (3 cm przy 2000 px/m) – większe różnice
(kosmyki włosów, inny kąt ręki) NIE są ciągnięte. Przesunięcia rozmyte szeroko po całym obrazie (jak duży miękki pędzel),
jeden gładki przebieg: żadnego lokalnego rozpychania pikseli, grafika zostaje ostra. Przód/tył nie przechodzą przez ten skrypt.

    rozciagnij_widok.py <wzorzec.png> <widok_rej.png> <widok_rej_odl.png> <wyjscie.png> [podglad.jpg] [--cel 0.98] [--maks 60] [--sigma 150]

Wynik: <wyjscie>.png, <wyjscie>_odl.png (odległość od krawędzi sylwetki grafiki po dosunięciu, prześwity zachowane); „@@ {json}”.
"""
import json
import sys

import cv2
import numpy as np
from scipy import ndimage
from scipy.spatial import cKDTree

_opc = {"--cel", "--gladkosc", "--maks", "--sigma"}; _pom = {sys.argv[sys.argv.index(o) + 1] for o in _opc if o in sys.argv}
args = [a for a in sys.argv[1:] if not a.startswith("--") and a not in _pom]
opt = lambda n, d: float(sys.argv[sys.argv.index(n) + 1]) if n in sys.argv else d
cel, MAKS, SIGMA = opt("--cel", 0.98), opt("--maks", 60.0), opt("--sigma", 150.0)
wz = cv2.imread(args[0], cv2.IMREAD_UNCHANGED); img = cv2.imread(args[1]); odl = cv2.imread(args[2], cv2.IMREAD_GRAYSCALE)
mr = wz[..., 3] > 128
mzd = odl > 0; mz = ndimage.binary_fill_holes(mzd)
H, W = mr.shape
gx, gy = np.meshgrid(np.arange(W, dtype=np.float32), np.arange(H, dtype=np.float32))


def iou(a, b):
    return float((a & b).sum() / max((a | b).sum(), 1))


def obrys(m):
    cs, _ = cv2.findContours(m.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    return np.vstack([c[:, 0, :] for c in cs if len(c) > 50]).astype(np.float64)


historia = [iou(mz, mr)]
mx, my = gx.copy(), gy.copy()
mz_akt = mz.copy(); przes_max = 0.0; dopasowane = 0; pominiete = 0
for it in range(2):                                           # drugi przebieg tylko domyka resztę po pierwszym
    if historia[-1] >= cel:
        break
    pz = obrys(mz_akt); pr = obrys(mr)
    d, j = cKDTree(pr).query(pz)                              # najbliższy punkt obrysu bryły dla każdego punktu obrysu grafiki
    ok = d <= MAKS                                            # tylko małe różnice; reszta zostaje jak jest
    dopasowane, pominiete = int(ok.sum()), int((~ok).sum())
    if ok.sum() < 20:
        break
    wekt = pr[j] - pz                                         # dokąd ma trafić krawędź grafiki (w układzie wyniku)
    # pole przesunięć: rozmycie znormalizowane (duży miękki pędzel) z punktów krawędzi; mapa wsteczna wynik -> źródło = -wekt
    S = np.zeros((H, W, 2), np.float32); Wg = np.zeros((H, W), np.float32)
    ys = np.clip(pz[ok, 1].astype(int), 0, H - 1); xs = np.clip(pz[ok, 0].astype(int), 0, W - 1)
    np.add.at(S, (ys, xs), wekt[ok].astype(np.float32)); np.add.at(Wg, (ys, xs), 1.0)
    q = 4                                                     # rozmycie na 1/4 rozdzielczości (szybko), potem powiększone
    Sq = cv2.resize(S, (W // q, H // q), interpolation=cv2.INTER_AREA); Wq = cv2.resize(Wg, (W // q, H // q), interpolation=cv2.INTER_AREA)
    Sb = cv2.GaussianBlur(Sq, (0, 0), SIGMA / q); Wb = cv2.GaussianBlur(Wq, (0, 0), SIGMA / q)
    pole = Sb / np.maximum(Wb, 1e-6)[..., None]
    pole *= np.clip(Wb / (Wb.max() * 0.02), 0, 1)[..., None]  # daleko od krawędzi pole wygasa do zera (brzeg kadru stoi)
    dx = cv2.resize(pole[..., 0], (W, H), interpolation=cv2.INTER_LINEAR); dy = cv2.resize(pole[..., 1], (W, H), interpolation=cv2.INTER_LINEAR)
    n = np.sqrt(dx ** 2 + dy ** 2); sk = np.minimum(1.0, MAKS / np.maximum(n, 1e-6)); dx *= sk; dy *= sk   # nigdy więcej niż MAKS
    mx2 = cv2.remap(mx, gx - dx, gy - dy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    my2 = cv2.remap(my, gx - dx, gy - dy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    mz2 = cv2.remap(mz.astype(np.uint8) * 255, mx2, my2, cv2.INTER_LINEAR) > 128
    i2 = iou(mz2, mr)
    if i2 <= historia[-1] + 0.0005:
        break
    mx, my, mz_akt = mx2, my2, mz2; historia.append(i2); przes_max = float(np.sqrt((mx - gx) ** 2 + (my - gy) ** 2)[mr].max())
wy = cv2.remap(img, mx, my, cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
cv2.imwrite(args[3], wy)
mzd_akt = cv2.remap(mzd.astype(np.uint8) * 255, mx, my, cv2.INTER_LINEAR) > 128
odl2 = cv2.distanceTransform(mzd_akt.astype(np.uint8), cv2.DIST_L2, 5)
cv2.imwrite(args[3].replace(".png", "_odl.png"), np.clip(odl2, 0, 255).astype(np.uint8))
przes = np.sqrt((mx - gx) ** 2 + (my - gy) ** 2)[mr]
print("@@", json.dumps({"iou_przed": round(historia[0], 3), "iou": round(historia[-1], 3), "iteracje": len(historia) - 1, "punkty_dosuniete": dopasowane, "punkty_pominiete_ponad_maks": pominiete,
                        "przesuniecie_max_px": round(float(przes.max()) if przes.size else 0, 1), "przesuniecie_srednie_px": round(float(przes.mean()) if przes.size else 0, 1)}))
if len(args) > 4 and args[4].endswith(".jpg"):
    a = cv2.resize(cv2.cvtColor(wz, cv2.COLOR_BGRA2BGR), (1000, 1000)); b = cv2.resize(img, (1000, 1000)); c = cv2.resize(wy, (1000, 1000))
    m3 = cv2.resize(((mz_akt ^ mr) * 255).astype(np.uint8), (1000, 1000))
    cv2.imwrite(args[4], np.hstack([a, b, c, cv2.cvtColor(m3, cv2.COLOR_GRAY2BGR)]))
