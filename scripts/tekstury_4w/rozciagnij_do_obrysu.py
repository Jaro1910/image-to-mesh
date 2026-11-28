"""Rozciągnięcie całej grafiki widoku do obrysu bryły (autor 1.11.2026): maska bryły, obrys grafiki -> obrys bryły, jedna gładka
deformacja całego obrazu (thin-plate), bez wierszy, bez prostokątnego obrysu, bez rozpychania pojedynczych pikseli.
Punkt wyjścia: skala jednolita z pola sylwetek i środek ciężkości (bez dopasowania do samego tułowia).
Góra/dół: --obrot_auto liczy obie orientacje (0°, 180°) i wybiera tę, której treść po rozciągnięciu bardziej zgadza się z bryłą.
    rozciagnij_do_obrysu.py <wzorzec.png> <grafika.png> <grafika_wyp.png> <wyjscie.png> [--obrot_auto] [--profil] [--cel 0.98]
Profil: start od jednego przekształcenia całego obrazu po sylwetce; rozciąganie zostaje tylko, gdy poprawia pokrycie.
Wynik: <wyjscie>.png, <wyjscie>_odl.png, <wyjscie>_zrodlo.png (grafika w wybranej orientacji); „@@ {json}”."""
import json, sys
import cv2, numpy as np
from scipy import ndimage
from scipy.interpolate import RBFInterpolator
A = [a for a in sys.argv[1:] if not a.startswith("--")]
AUTO = "--obrot_auto" in sys.argv; PROFIL = "--profil" in sys.argv; CEL = 0.98; N = 400; ZAM = 25
wz = cv2.imread(A[0], cv2.IMREAD_UNCHANGED); mr = wz[..., 3] > 128; H, W = mr.shape; org0 = cv2.imread(A[1]); wyp0 = cv2.imread(A[2])
def maski(org):
    bg = np.median(org[:200, :200].reshape(-1, 3), 0); roz = np.abs(org.astype(int) - bg).sum(2); j = roz < 60
    l, _ = ndimage.label(j); br = np.unique(np.concatenate([l[0], l[-1], l[:, 0], l[:, -1]])); p = ~np.isin(l, br[br > 0])
    l, n = ndimage.label(p); p = l == 1 + int(np.argmax(ndimage.sum(p, l, range(1, n + 1))))
    d = (roz < 18) & p; l, n = ndimage.label(d); dz = np.zeros(p.shape, bool)
    if n:
        ar = ndimage.sum(d, l, range(1, n + 1))
        for i in np.flatnonzero(ar >= 200): dz[l == i + 1] = True
    return p, dz
def obrys(m, n=N):
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * ZAM + 1, 2 * ZAM + 1)); z = cv2.morphologyEx(m.astype(np.uint8), cv2.MORPH_CLOSE, k)
    c = max(cv2.findContours(z, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)[0], key=cv2.contourArea)[:, 0, :].astype(np.float64)
    if cv2.contourArea(c.astype(np.float32), True) < 0: c = c[::-1]
    c = np.r_[c, c[:1]]; d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(c, axis=0), axis=1))]; t = np.linspace(0, d[-1], n, endpoint=False)
    return np.c_[np.interp(t, d, c[:, 0]), np.interp(t, d, c[:, 1])]
def zgodnosc(a, b):
    """Ciągłe dopasowanie punktów obrysów (przesunięcie cykliczne + programowanie dynamiczne): a[i] <-> b[idx[i]], kolejność zachowana."""
    sh = int(np.argmin([((a - np.roll(b, -s, 0)) ** 2).sum() for s in range(0, N, 2)])) * 2; b2 = np.roll(b, -sh, 0)
    C = np.linalg.norm(a[:, None] - b2[None], axis=2); P = 80; D = np.full((N, N), np.inf); D[0, 0] = C[0, 0]; ruch = np.zeros((N, N), np.int8)
    for i in range(N):
        for j in range(max(0, i - P), min(N, i + P + 1)):
            if i == j == 0: continue
            o = (D[i - 1, j - 1] if i and j else np.inf, D[i - 1, j] if i else np.inf, D[i, j - 1] if j else np.inf); r = int(np.argmin(o)); D[i, j] = C[i, j] + o[r]; ruch[i, j] = r
    i = j = N - 1; idx = np.zeros(N)
    while True:
        idx[i] = j
        if i == 0 and j == 0: break
        r = ruch[i, j]; i, j = (i - 1, j - 1) if r == 0 else (i - 1, j) if r == 1 else (i, j - 1)
    return b2[np.round(ndimage.gaussian_filter1d(idx, 2)).astype(int).clip(0, N - 1)]
def iou(a, b): return float((a & b).sum() / max((a | b).sum(), 1))
gx, gy = np.meshgrid(np.arange(W, dtype=np.float32), np.arange(H, dtype=np.float32)); pr = obrys(mr); cr = np.array(ndimage.center_of_mass(mr))[::-1]; Ar = mr.sum()
def licz(rot):
    org = cv2.rotate(org0, cv2.ROTATE_180) if rot else org0; wyp = cv2.rotate(wyp0, cv2.ROTATE_180) if rot else wyp0
    p, dz = maski(org); cz = np.array(ndimage.center_of_mass(p))[::-1]; s = float(np.sqrt(p.sum() / Ar))     # s: px grafiki na px kadru
    Af = np.array([[s, 0, cz[0] - s * cr[0]], [0, s, cz[1] - s * cr[1]]], np.float32)            # kadr -> grafika
    if PROFIL:
        q4 = 4; bl = lambda m: cv2.GaussianBlur(cv2.resize(m.astype(np.float32), (m.shape[1] // q4, m.shape[0] // q4), interpolation=cv2.INTER_AREA), (0, 0), 3)
        Aq = Af.copy(); Aq[:, 2] /= q4
        try:
            _, Aq = cv2.findTransformECC(bl(mr), bl(p), Aq, cv2.MOTION_AFFINE, (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 300, 1e-6), None, 5)
            A2 = Aq.copy(); A2[:, 2] *= q4
            if abs(np.linalg.det(A2[:, :2]) / s ** 2 - 1) < 0.15: Af = A2
        except cv2.error: pass
    Lin, Tr = Af[:, :2].astype(np.float64), Af[:, 2].astype(np.float64); s = float(np.sqrt(abs(np.linalg.det(Lin)))); Odw = np.linalg.inv(Lin)
    S = lambda q: q @ Lin.T + Tr
    mx0 = (Af[0, 0] * gx + Af[0, 1] * gy + Af[0, 2]).astype(np.float32); my0 = (Af[1, 0] * gx + Af[1, 1] * gy + Af[1, 2]).astype(np.float32)
    war = lambda im, mx, my, f=cv2.INTER_LINEAR: cv2.remap(im, mx, my, f, borderMode=cv2.BORDER_REPLICATE)
    m0 = war(p.astype(np.uint8) * 255, mx0, my0) > 128; i0 = iou(m0, mr); r = {"obrot": 180 if rot else 0, "skala": round(s, 4), "iou_przed": round(i0, 3)}
    if i0 >= CEL:
        mx, my = mx0, my0; r["rozciagniecie_max_px"] = 0.0; r["zawiniecia_proc"] = 0.0
    else:
        pz = obrys(p); kor = zgodnosc(pr, (pz - Tr) @ Odw.T); cel = S(kor)
        b = np.array([[x, y] for x in np.linspace(0, W - 1, 9) for y in (0, H - 1)] + [[x, y] for y in np.linspace(0, H - 1, 9)[1:-1] for x in (0, W - 1)], float)
        P = np.r_[pr[::2], b] / 1000; V = np.r_[cel[::2] - S(pr[::2]), np.zeros((len(b), 2))]
        rbf = RBFInterpolator(P, V, kernel="thin_plate_spline", smoothing=0.5)
        q = 10; sx, sy = np.meshgrid(np.linspace(0, W - 1, W // q), np.linspace(0, H - 1, H // q)); pole = rbf(np.c_[sx.ravel(), sy.ravel()] / 1000).reshape(H // q, W // q, 2).astype(np.float32)
        dx = cv2.resize(pole[..., 0], (W, H), interpolation=cv2.INTER_CUBIC); dy = cv2.resize(pole[..., 1], (W, H), interpolation=cv2.INTER_CUBIC)
        mx, my = mx0 + dx, my0 + dy
        fxx, fxy = np.gradient(cv2.resize(mx, (W // q, H // q))); fyx, fyy = np.gradient(cv2.resize(my, (W // q, H // q))); jac = fxy * fyx - fxx * fyy
        mm = cv2.resize(mr.astype(np.uint8), (W // q, H // q), interpolation=cv2.INTER_NEAREST) > 0
        r["rozciagniecie_max_px"] = round(float(np.hypot(dx, dy)[mr].max() / s), 1); r["rozciagniecie_srednie_px"] = round(float(np.hypot(dx, dy)[mr].mean() / s), 1); r["zawiniecia_proc"] = round(float((np.sign(jac[mm]) != np.sign(np.median(jac[mm]))).mean() * 100), 2)
        if iou(war(p.astype(np.uint8) * 255, mx, my) > 128, mr) <= i0 + 0.002:                   # rozciąganie nie pomaga: zostaje samo wpasowanie
            mx, my = mx0, my0; r.update({"rozciagniecie_max_px": 0.0, "rozciagniecie_srednie_px": 0.0, "zawiniecia_proc": 0.0, "rozciagniecie": "odrzucone, bez poprawy"})
    m = war(p.astype(np.uint8) * 255, mx, my) > 128; d = war(dz.astype(np.uint8) * 255, mx, my) > 128; wy = war(wyp, mx, my, cv2.INTER_CUBIC); r["iou"] = round(iou(m, mr), 3)
    sm = lambda a: cv2.GaussianBlur(cv2.resize(a, (1000, 1000), interpolation=cv2.INTER_AREA).astype(np.float32), (0, 0), 8)
    mw = cv2.resize((mr & m).astype(np.uint8), (1000, 1000), interpolation=cv2.INTER_NEAREST) > 0; a, b_ = sm(wz[..., :3]), sm(wy)
    r["zgodnosc_tresci"] = round(float(np.mean([np.corrcoef(a[..., c][mw], b_[..., c][mw])[0, 1] for c in range(3)])), 3)
    return r, wy, m & ~d, org
wyn = [licz(False)] + ([licz(True)] if AUTO else []); naj = max(wyn, key=lambda x: x[0]["zgodnosc_tresci"]); r, wy, m, org = naj
cv2.imwrite(A[3], wy); cv2.imwrite(A[3].replace(".png", "_odl.png"), np.clip(cv2.distanceTransform(m.astype(np.uint8), cv2.DIST_L2, 5), 0, 255).astype(np.uint8)); cv2.imwrite(A[3].replace(".png", "_zrodlo.png"), org)
if AUTO: r["porownanie_obrotow"] = {str(x[0]["obrot"]): {"zgodnosc_tresci": x[0]["zgodnosc_tresci"], "iou": x[0]["iou"]} for x in wyn}
print("@@", json.dumps(r, ensure_ascii=False))
