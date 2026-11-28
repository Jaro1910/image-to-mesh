"""Dociągnięcie całej grafiki widoku do obrysu bryły (autor 1.11.2026): jedna gładka deformacja całego obrazu, od ruchu całych części
ciała do coraz drobniejszego. Bez dopasowywania punktów obrysu: kształt grafiki płynie ku kształtowi bryły po polach odległości od krawędzi
(demons), każdy krok wygładzony i składany z poprzednimi; hamulec nie pozwala obrazowi zapaść się w jednym miejscu. Treść wewnątrz sylwetki
nie jest oceniana. Orientacja grafiki musi być już poprawna – skrypt jej nie zmienia.

    dociagnij_do_bryly.py <wzorzec.png> <grafika.png> <wyjscie.png> [podglad.jpg] [--cel 0.98]

Wynik: <wyjscie>.png, <wyjscie>_odl.png (px od krawędzi postaci, 0 = poza); „@@ {json}”. iou: sylwetki domknięte (bez przerw między kosmykami),
iou_surowe: maski bez domknięcia.
"""
import json
import sys

import cv2
import numpy as np
from scipy import ndimage

_opc = {"--cel"}; _pom = {sys.argv[sys.argv.index(o) + 1] for o in _opc if o in sys.argv}
args = [a for a in sys.argv[1:] if not a.startswith("--") and a not in _pom]
CEL = float(sys.argv[sys.argv.index("--cel") + 1]) if "--cel" in sys.argv else 0.98
N = 1000                                             # bok siatki roboczej (px): kwadrat wokół bryły z marginesem, nie cały kadr
POZIOMY = ((250, 12), (250, 6), (500, 6), (1000, 6), (1000, 3))   # (rozdzielczość, wygładzenie kroku w px tej rozdzielczości)
ITER = 200; KROK = 1.5; SILA = 3.0; DOMK = 8; ODCIECIE = 30      # ODCIECIE: px siatki poza obrysem bryły po wpasowaniu

wz = cv2.imread(args[0], cv2.IMREAD_UNCHANGED); org = cv2.imread(args[1])
H, W = wz.shape[:2]


def maska_grafiki(a):
    """Postać = największa spójna część poza tłem połączonym z brzegiem obrazu; tło wypełnione kolorem najbliższego piksela postaci."""
    bg = np.median(a[:30, :30].reshape(-1, 3), 0); jasne = np.abs(a.astype(int) - bg).sum(2) < 60
    lab, _ = ndimage.label(jasne); brzeg = np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))
    tlo = np.isin(lab, brzeg[brzeg > 0]); lab, n = ndimage.label(~tlo)
    m = lab == 1 + int(np.argmax(ndimage.sum(~tlo, lab, range(1, n + 1))))
    _, (iy, ix) = ndimage.distance_transform_edt(~m, return_indices=True)
    return m, a[iy, ix]


def domknij(m, r):
    """Sylwetka bez przerw między kosmykami i bez dziur (do płynięcia kształtu i oceny)."""
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))
    return ndimage.binary_fill_holes(cv2.morphologyEx(m.astype(np.uint8), cv2.MORPH_CLOSE, k) > 0)


def sdf(m):
    """Odległość od krawędzi: dodatnia wewnątrz, ujemna na zewnątrz."""
    u = m.astype(np.uint8)
    return (cv2.distanceTransform(u, cv2.DIST_L2, 5) - cv2.distanceTransform(1 - u, cv2.DIST_L2, 5)).astype(np.float32)


def iou(a, b):
    return float((a & b).sum() / max((a | b).sum(), 1))


mr = wz[..., 3] > 128; mz, wyp = maska_grafiki(org)
# siatka robocza: kwadrat wokół bryły; rama -> siatka: x_s = (x_k - X0) / PK
ys_, xs_ = np.where(mr); bok = int(max(np.ptp(ys_), np.ptp(xs_)) * 1.12); X0 = (xs_.min() + xs_.max() - bok) / 2; Y0 = (ys_.min() + ys_.max() - bok) / 2; PK = bok / N
Rama = np.float32([[1 / PK, 0, -X0 / PK], [0, 1 / PK, -Y0 / PK]])
Tsur = cv2.warpAffine(mr.astype(np.uint8) * 255, Rama, (N, N), flags=cv2.INTER_AREA) > 128
T = domknij(Tsur, DOMK)
mzd = domknij(mz, max(int(DOMK * org.shape[0] / N * 0.5), 2))

# start: skala i przesunięcie dające największe pokrycie (przesunięcie z korelacji FFT, skala z siatki), bez obrotów i odbić
q = 4; Tq = cv2.resize(T.astype(np.float32), (N // q, N // q), interpolation=cv2.INTER_AREA); FT = np.fft.rfft2(Tq)
ys, xs = np.where(mzd); pole = np.sqrt(mzd.sum() / T.sum())   # px grafiki na px siatki przy równym polu
c = mzd[ys.min():ys.max() + 1, xs.min():xs.max() + 1].astype(np.float32); naj = (-1, None)
for sk in pole * np.linspace(0.7, 1.5, 33):
    f = 1 / (sk * q); r = cv2.resize(c, (max(int(c.shape[1] * f), 1), max(int(c.shape[0] * f), 1)), interpolation=cv2.INTER_AREA)
    if max(r.shape) >= N // q:
        continue
    P = np.zeros_like(Tq); P[:r.shape[0], :r.shape[1]] = r
    kor = np.fft.irfft2(FT * np.conj(np.fft.rfft2(P)), s=Tq.shape)
    dy, dx = np.unravel_index(int(np.argmax(kor)), kor.shape); w = float(kor[dy, dx] / (Tq.sum() + r.sum() - kor[dy, dx]))
    if w > naj[0]:
        naj = (w, (sk, dx * q, dy * q))
sk, dx, dy = naj[1]
A = np.array([[sk, 0, xs.min() - sk * dx], [0, sk, ys.min() - sk * dy]], np.float32)   # siatka -> grafika
M0 = cv2.warpAffine(mzd.astype(np.uint8), A, (N, N), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP) > 0
iou_start = iou(M0, T)
# części grafiki daleko poza bryłą (np. druga noga, której bryła z tego widoku nie ma) nie mają czego pokrywać: poza płynięciem, inaczej ściskają się w nitkę
_lab, _n = ndimage.label(M0 & (sdf(T) > -ODCIECIE))
M0f = _lab == 1 + int(np.argmax(ndimage.sum(_lab > 0, _lab, range(1, _n + 1))))
Zach = cv2.warpAffine(M0f.astype(np.uint8), A, (org.shape[1], org.shape[0]), flags=cv2.INTER_NEAREST) > 0   # to samo w pikselach grafiki
Zach = cv2.dilate(Zach.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0


def pochodne(d):
    return (cv2.Sobel(d[..., 0], cv2.CV_32F, 1, 0, ksize=3) / 8 + 1, cv2.Sobel(d[..., 0], cv2.CV_32F, 0, 1, ksize=3) / 8,
            cv2.Sobel(d[..., 1], cv2.CV_32F, 1, 0, ksize=3) / 8, cv2.Sobel(d[..., 1], cv2.CV_32F, 0, 1, ksize=3) / 8 + 1)


# deformacja: φ(x) = x + d(x), M(φ(x)) ma się pokryć z T(x); d liczone od najgrubszej rozdzielczości
dxy = np.zeros((POZIOMY[0][0], POZIOMY[0][0], 2), np.float32); historia = [round(iou_start, 3)]; iou_akt = iou_start
for n_, sigma in POZIOMY:
    if dxy.shape[0] != n_:
        dxy = cv2.resize(dxy, (n_, n_), interpolation=cv2.INTER_LINEAR) * (n_ / dxy.shape[0])
    Tn = cv2.resize(T.astype(np.uint8), (n_, n_), interpolation=cv2.INTER_AREA) > 0 if n_ != N else T
    Mn = cv2.resize(M0f.astype(np.uint8), (n_, n_), interpolation=cv2.INTER_AREA) > 0 if n_ != N else M0f
    St, Sm = sdf(Tn), sdf(Mn); gy, gx = np.mgrid[0:n_, 0:n_].astype(np.float32); hamulec = np.ones((n_, n_), np.float32)
    Tgx = cv2.Sobel(St, cv2.CV_32F, 1, 0, ksize=3) / 8; Tgy = cv2.Sobel(St, cv2.CV_32F, 0, 1, ksize=3) / 8
    poprz = iou_akt; bez_poprawy = 0
    for it in range(ITER):
        S = cv2.remap(Sm, gx + dxy[..., 0], gy + dxy[..., 1], cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        Gx = cv2.Sobel(S, cv2.CV_32F, 1, 0, ksize=3) / 8; Gy = cv2.Sobel(S, cv2.CV_32F, 0, 1, ksize=3) / 8
        roz = np.clip(St - S, -SILA, SILA); mian = Gx * Gx + Gy * Gy + 1e-2     # siła nie maleje z odległością
        # druga siła, po kształcie bryły, tylko dla tła wewnątrz obrysu: wychodzi na zewnątrz (nie ma którędy po samym kształcie grafiki, np. przerwa między nogami)
        tlo_w = (St > 0) & (S <= 0); blisko = St > -ODCIECIE * n_ / N      # daleko poza obrysem nie ma powierzchni: bez siły, nic tam nie wyciąga nitek
        fx = (roz * Gx / mian + tlo_w * roz * Tgx) * blisko; fy = (roz * Gy / mian + tlo_w * roz * Tgy) * blisko
        ux = cv2.GaussianBlur(fx, (0, 0), sigma) * hamulec; uy = cv2.GaussianBlur(fy, (0, 0), sigma) * hamulec
        m_ = max(float(np.sqrt(ux * ux + uy * uy).max()), 1e-6); ux *= KROK / m_; uy *= KROK / m_   # krok zawsze KROK px na maksimum
        px, py = gx + ux, gy + uy
        d0 = cv2.remap(dxy[..., 0], px, py, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE); d1 = cv2.remap(dxy[..., 1], px, py, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
        dxy[..., 0] = ux + d0; dxy[..., 1] = uy + d1
        a_, b_, c_, d_ = pochodne(dxy); j_ = a_ * d_ - b_ * c_
        hamulec = cv2.GaussianBlur(np.clip((j_ - 0.05) / 0.15, 0, 1), (0, 0), 2)      # lokalnie stop, gdy obraz zapadłby się ponad 20×
        if it % 10 == 9:
            S = cv2.remap(Sm, gx + dxy[..., 0], gy + dxy[..., 1], cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
            iou_akt = iou(S > 0, Tn)
            if iou_akt >= CEL + 0.003:
                break
            bez_poprawy = bez_poprawy + 1 if iou_akt < poprz + 0.0003 else 0; poprz = max(poprz, iou_akt)
            if bez_poprawy >= 4:
                break
    historia.append(round(iou_akt, 3))
    if iou_akt >= CEL + 0.003:
        break
if dxy.shape[0] != N:
    dxy = cv2.resize(dxy, (N, N), interpolation=cv2.INTER_LINEAR) * (N / dxy.shape[0])

# jakość deformacji: lokalne rozciągnięcie i zawinięcia
a_, b_, c_, d_ = pochodne(dxy); jac = a_ * d_ - b_ * c_
przes = np.hypot(dxy[..., 0], dxy[..., 1])[T]; rozc = 1 / np.maximum(jac[T], 1e-3)

# wynik w pełnej rozdzielczości kadru
Fx, Fy = np.meshgrid(((np.arange(W) - X0) / PK).astype(np.float32), ((np.arange(H) - Y0) / PK).astype(np.float32))
pdx = cv2.remap(dxy[..., 0], Fx, Fy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE); pdy = cv2.remap(dxy[..., 1], Fx, Fy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
qx, qy = Fx + pdx, Fy + pdy
mx = A[0, 0] * qx + A[0, 1] * qy + A[0, 2]; my = A[1, 0] * qx + A[1, 1] * qy + A[1, 2]
wy = cv2.remap(wyp, mx, my, cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE); cv2.imwrite(args[2], wy)
mw = cv2.remap((mz & Zach).astype(np.uint8) * 255, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT) > 128
odl = cv2.distanceTransform(mw.astype(np.uint8), cv2.DIST_L2, 5)
cv2.imwrite(args[2].replace(".png", "_odl.png"), np.clip(odl, 0, 255).astype(np.uint8))
mwd = cv2.remap((mzd & Zach).astype(np.uint8) * 255, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT) > 128
iou_kon = iou(mwd, domknij(mr, int(DOMK * PK)))
print("@@", json.dumps({"iou_start": round(iou_start, 3), "iou": round(iou_kon, 3), "iou_surowe": round(iou(mw, mr), 3), "poziomy": historia, "skala": round(float(sk / PK), 4),
                        "przesuniecie_max_px": round(float(przes.max() * PK), 1), "przesuniecie_srednie_px": round(float(przes.mean() * PK), 1),
                        "rozciagniecie_max": round(float(np.percentile(rozc, 99.9)), 2), "zawiniecia_proc": round(float((jac[T] <= 0).mean() * 100), 3)}))
if len(args) > 3 and args[3].endswith(".jpg"):
    k = lambda a: cv2.resize(cv2.warpAffine(a, Rama, (N, N), flags=cv2.INTER_AREA), (800, 800), interpolation=cv2.INTER_AREA)
    a_ = wz[..., :3].copy(); a_[~mr] = 255; b_ = wy.copy(); b_[~mw] = 255
    c_ = cv2.warpAffine(wyp, A, (N, N), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP, borderMode=cv2.BORDER_REPLICATE); c_[~M0] = 255
    ob = b_.copy(); kont, _ = cv2.findContours(mr.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE); cv2.drawContours(ob, kont, -1, (0, 0, 255), 3)
    cv2.imwrite(args[3], np.hstack([k(a_), cv2.resize(c_, (800, 800), interpolation=cv2.INTER_AREA), k(ob)]), [cv2.IMWRITE_JPEG_QUALITY, 88])
