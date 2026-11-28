"""Zdjęcie widoku (4k, tło wypełnione) przeniesione do kadru renderu bryły (ortho 2000 px/m, 4000×4000):
obrys -> ECC afiniczne na sylwetkach -> ECC głowy na obrazie (przyjęte tylko gdy bliskie tożsamości).
rejestruj_widok.py <wzorzec.png> <zdjecie_4k.png> <zdjecie_wyp.png> <wyjscie.png> [podglad.jpg]"""
import sys as _sys_sc, pathlib as _pl_sc; _sys_sc.path.insert(0, str(_pl_sc.Path(__file__).resolve().parents[1])); from sciezki import sciezka, CODE as KOD_PROGRAMU  # noqa: E402,E401 – ścieżki: configs/sciezki.json (UI ⚙ Ścieżki)
import sys, json
import cv2, numpy as np
from scipy import ndimage
wz = cv2.imread(sys.argv[1], cv2.IMREAD_UNCHANGED); org = cv2.imread(sys.argv[2]); wyp = cv2.imread(sys.argv[3])
mr = (wz[..., 3] > 128).astype(np.uint8)
bg = np.median(org[:200, :200].reshape(-1, 3), 0)
jasne = np.abs(org.astype(int) - bg).sum(2) < 60
lab, _ = ndimage.label(jasne)
brzeg = np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))
post = ~np.isin(lab, brzeg[brzeg > 0])
lab, n = ndimage.label(post); post = lab == 1 + int(np.argmax(ndimage.sum(post, lab, range(1, n + 1))))
mz = post.astype(np.uint8)
# prześwity (autor 1.11): zamknięte obszary w kolorze tła wewnątrz sylwetki (między włosami, gałęziami, pod pachą) nie są zdjęciem
# postaci – tam ma zostać tekstura TRELLIS. Odróżnione od jasnych detali (białka oczu, chusta): kolor tła z tolerancją 18,
# pole >= 200 px, otoczenie wyraźnie innego koloru niż tło; oczy (z kaskady, przód) wyłączone niżej.
roz = np.abs(org.astype(int) - bg).sum(2)
_dz = (roz < 18) & post; _lab, _nd = ndimage.label(_dz); DZIURY = np.zeros(post.shape, bool); PRZESWITY = 0
if _nd:
    _ar = ndimage.sum(_dz, _lab, range(1, _nd + 1))
    for _i, _sl in enumerate(ndimage.find_objects(_lab), 1):
        if _ar[_i - 1] < 200: continue
        y0_, y1_ = max(_sl[0].start - 10, 0), min(_sl[0].stop + 10, post.shape[0]); x0_, x1_ = max(_sl[1].start - 10, 0), min(_sl[1].stop + 10, post.shape[1])
        m_ = _lab[y0_:y1_, x0_:x1_] == _i; ring = ndimage.binary_dilation(m_, iterations=8) & ~m_ & post[y0_:y1_, x0_:x1_]
        if ring.any() and roz[y0_:y1_, x0_:x1_][ring].mean() >= 100:
            DZIURY[y0_:y1_, x0_:x1_] |= m_; PRZESWITY += 1
def ramka(m):
    ys, xs = np.where(m); return xs.min(), xs.max(), ys.min(), ys.max()
def srodek_gory(m, y0, y1):
    g = m[y0:y0 + int(0.3 * (y1 - y0))]; return np.where(g)[1].mean()
rx0, rx1, ry0, ry1 = ramka(mr); zx0, zx1, zy0, zy1 = ramka(mz)
s = (zy1 - zy0) / (ry1 - ry0)
cx_r, cx_z = srodek_gory(mr, ry0, ry1), srodek_gory(mz, zy0, zy1)
A = np.array([[s, 0, cx_z - s * cx_r], [0, s, zy0 - s * ry0]], np.float32)      # render -> zdjęcie
RAMKA = "--ramka" in sys.argv                     # przód/tył: obrys na obrys (osobno poziom i pion), bez ECC sylwetki
if RAMKA:
    sx = (zx1 - zx0) / (rx1 - rx0)
    A = np.array([[sx, 0, zx0 - sx * rx0], [0, s, zy0 - s * ry0]], np.float32)
# ECC na sylwetkach (1/4 rozdzielczości)
q = 4
def mal(m, shape): return cv2.GaussianBlur(cv2.resize(m.astype(np.float32), (shape[1] // q, shape[0] // q), interpolation=cv2.INTER_AREA), (0, 0), 3)
t, i = mal(mr, mr.shape), mal(mz, mz.shape)
Aq = A.copy(); Aq[:, 2] /= q
try:
    if RAMKA: raise cv2.error("ramka")
    cc, Aq = cv2.findTransformECC(t, i, Aq, cv2.MOTION_AFFINE, (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 300, 1e-6), None, 5)
    A2 = Aq.copy(); A2[:, 2] *= q
    if abs(np.linalg.det(A2[:, :2]) / s**2 - 1) < 0.15: A = A2
except cv2.error as e:
    cc = None
H, W = mr.shape
gx, gy = np.meshgrid(np.arange(W, dtype=np.float32), np.arange(H, dtype=np.float32))
mx = A[0, 0] * gx + A[0, 1] * gy + A[0, 2]; my = A[1, 0] * gx + A[1, 1] * gy + A[1, 2]
# głowa: ECC na obrazie w ramce głowy renderu
glowa = None
hy0, hy1 = ry0, ry0 + int(0.16 * (ry1 - ry0))
_top = mr[ry0:ry0 + int(0.04 * (ry1 - ry0))]; _cx = int(np.where(_top)[1].mean())          # środek czubka głowy
_kol = mr[hy0:hy1].any(0); _l = _cx
while _l > 0 and _kol[_l - 1]: _l -= 1
_r = _cx
while _r < len(_kol) - 1 and _kol[_r + 1]: _r += 1
hx0, hx1 = _l - 60, _r + 60                                   # poza T: ręce na wysokości barków nie wchodzą do ramki głowy
war = lambda img: cv2.remap(img, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
wst = war(wyp)
wzrgb = wz[..., :3].copy()
def szary(a): return cv2.GaussianBlur(cv2.equalizeHist(cv2.cvtColor(a[hy0:hy1, hx0:hx1], cv2.COLOR_BGR2GRAY)), (0, 0), 3).astype(np.float32) / 255
try:
    if "--bez_glowy" in sys.argv: raise cv2.error("bez głowy")
    cc2, G = cv2.findTransformECC(szary(wzrgb), szary(wst), np.eye(2, 3, dtype=np.float32), cv2.MOTION_AFFINE,
                                  (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 300, 1e-6), None, 5)
    if abs(G[0, 0] - 1) < 0.1 and abs(G[1, 1] - 1) < 0.1 and abs(G[0, 1]) < 0.1 and abs(G[1, 0]) < 0.1 and np.abs(G[:, 2]).max() < 80:
        lx, ly = gx - hx0, gy - hy0
        dx = G[0, 0] * lx + G[0, 1] * ly + G[0, 2] - lx; dy = G[1, 0] * lx + G[1, 1] * ly + G[1, 2] - ly
        d = np.maximum.reduce([hx0 - gx, gx - hx1, hy0 - gy, gy - hy1, np.zeros_like(gx)])
        w = np.clip(1 - d / 150, 0, 1); w = w * w * (3 - 2 * w)
        mx2 = cv2.remap(mx, gx + w * dx, gy + w * dy, cv2.INTER_LINEAR); my2 = cv2.remap(my, gx + w * dx, gy + w * dy, cv2.INTER_LINEAR)
        mx, my = mx2, my2; glowa = [round(float(cc2), 3), np.round(G, 3).tolist()]
except cv2.error:
    pass
twarz = None; OCZY = []
if "--nos" in sys.argv:                      # przód: czubek nosa ze zdjęcia z detektora punktów twarzy (MediaPipe, punkt 1), bez współczynników;
    nu, nv_ = float(sys.argv[sys.argv.index("--nos") + 1]), float(sys.argv[sys.argv.index("--nos") + 2])   # brak twarzy = brak przesunięcia i zgłoszenie
    import mediapipe as mp
    from mediapipe.tasks.python import BaseOptions, vision
    MODEL = str(sciezka("wagi_mediapipe_twarz", wymagana=True))
    hh = ry1 - ry0; cy0, cy1, cx0, cx1 = max(ry0 - 20, 0), min(hy1 + int(0.06 * hh), H), max(hx0, 0), min(hx1, W)
    gl = war(wyp)[cy0:cy1, cx0:cx1]; q_ = max(gl.shape[:2]) / 1024.0; sm = cv2.resize(gl, (int(gl.shape[1] / q_), int(gl.shape[0] / q_)), interpolation=cv2.INTER_AREA)
    with vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(base_options=BaseOptions(model_asset_path=MODEL), num_faces=1, min_face_detection_confidence=0.2, min_face_presence_confidence=0.2)) as det:
        wyn = det.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(sm, cv2.COLOR_BGR2RGB)))
        wyn_b = None
        if "--twarz_punkty" in sys.argv:             # ten sam detektor na renderze bryły: twarz po średniej z oczu, nosa, ust i brody (autor 2.11.2026)
            _a = wz[cy0:cy1, cx0:cx1, 3:4].astype(np.float32) / 255; _b = (wz[cy0:cy1, cx0:cx1, :3] * _a + 255 * (1 - _a)).astype(np.uint8)
            wyn_b = det.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(cv2.resize(_b, (sm.shape[1], sm.shape[0]), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB)))
    fx = fy = None
    if wyn.face_landmarks:
        lm = wyn.face_landmarks[0]; pkt = lambda i: (cx0 + lm[i].x * sm.shape[1] * q_, cy0 + lm[i].y * sm.shape[0] * q_)
        fx, fy = pkt(1)
        if wyn_b is not None:
            PUNKTY = (159, 386, 33, 263, 1, 13, 152)
            if wyn_b.face_landmarks:
                lb = wyn_b.face_landmarks[0]; pb = lambda i: (cx0 + lb[i].x * sm.shape[1] * q_, cy0 + lb[i].y * sm.shape[0] * q_)
                fx, fy = np.mean([pkt(i) for i in PUNKTY], axis=0); nu, nv_ = np.mean([pb(i) for i in PUNKTY], axis=0)
            else:
                fx, fy = nu, nv_           # brak twarzy na bryle: bez przesunięcia, zgłoszone w wyniku
        for oko in ((33, 133, 159, 145), (362, 263, 386, 374)):
            p_ = np.array([pkt(i) for i in oko]); OCZY.append([p_[:, 0].min(), p_[:, 1].min(), np.ptp(p_[:, 0]), np.ptp(p_[:, 1])])
        d = np.maximum.reduce([hx0 - gx, gx - hx1, hy0 - gy, gy - hy1, np.zeros_like(gx)])
        w = np.clip(1 - d / 150, 0, 1); w = w * w * (3 - 2 * w)
        px_, py_ = (gx + w * (fx - nu)).astype(np.float32), (gy + w * (fy - nv_)).astype(np.float32)
        mx = cv2.remap(mx, px_, py_, cv2.INTER_LINEAR); my = cv2.remap(my, px_, py_, cv2.INTER_LINEAR)
        OCZY = [[ox + (nu - fx), oy + (nv_ - fy), ow, oh] for ox, oy, ow, oh in OCZY]
    twarz = {"nos_bryly_px": [round(nu), round(nv_)], "nos_zdjecia_px": None if fx is None else [round(fx), round(fy)], "metoda": ("punkty twarzy: bryla i zdjecie" if wyn_b is not None and wyn_b.face_landmarks else "BRAK TWARZY NA BRYLE" if wyn_b is not None else "mediapipe punkt 1"),
             "przesuniecie_px": None if fx is None else [round(nu - fx), round(nv_ - fy)], "zastosowano": fx is not None}
elif "--twarz" in sys.argv and glowa is None:      # przód bez nosa: ECC na samej twarzy (stary tryb)
    Hh, Wh = hy1 - hy0, hx1 - hx0 - 120          # afiniczne tylko gdy bliskie przesunięciu
    fy0, fy1 = hy0 + int(0.30 * Hh), hy0 + int(0.95 * Hh); fx0, fx1 = hx0 + 60 + int(0.2 * Wh), hx1 - 60 - int(0.2 * Wh)
    def sz(a): return cv2.GaussianBlur(cv2.equalizeHist(cv2.cvtColor(np.ascontiguousarray(a[fy0:fy1, fx0:fx1]), cv2.COLOR_BGR2GRAY)), (0, 0), 3).astype(np.float32) / 255
    kr = (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 500, 1e-6)
    try:
        cc3, G = cv2.findTransformECC(sz(wzrgb), sz(war(wyp)), np.eye(2, 3, dtype=np.float32), cv2.MOTION_TRANSLATION, kr, None, 5)
        try:
            cc4, G4 = cv2.findTransformECC(sz(wzrgb), sz(war(wyp)), G.copy(), cv2.MOTION_AFFINE, kr, None, 5)
            if cc4 >= cc3 and np.abs(G4[:, :2] - np.eye(2)).max() < 0.08:
                cc3, G = cc4, G4
        except cv2.error:
            pass
        if cc3 > 0.3 and np.abs(G[:, 2]).max() < 100:
            lx, ly = gx - float(fx0), gy - float(fy0)
            dx = G[0, 0] * lx + G[0, 1] * ly + G[0, 2] - lx; dy = G[1, 0] * lx + G[1, 1] * ly + G[1, 2] - ly
            d = np.maximum.reduce([hx0 - gx, gx - hx1, hy0 - gy, gy - hy1, np.zeros_like(gx)])     # cała głowa, zejście 150 px
            w = np.clip(1 - d / 150, 0, 1); w = w * w * (3 - 2 * w)
            px, py = (gx + w * dx).astype(np.float32), (gy + w * dy).astype(np.float32)
            mx2 = cv2.remap(mx, px, py, cv2.INTER_LINEAR); my2 = cv2.remap(my, px, py, cv2.INTER_LINEAR)
            mx, my = mx2, my2; twarz = [round(float(cc3), 3), np.round(G, 3).tolist()]
    except cv2.error:
        pass
if "--wiersze" in sys.argv:                 # profil: krawędzie sylwetki w każdym wierszu na krawędzie bryły
    mw0 = war(mz * 255) > 128
    def kraw(m):
        l = np.full(H, np.nan); r = np.full(H, np.nan)
        for y in range(H):
            xs = np.flatnonzero(m[y])
            if len(xs) > 20: l[y], r[y] = xs[0], xs[-1]
        return l, r
    lr, rr = kraw(mr > 0); lp, rp = kraw(mw0)
    ok = ~(np.isnan(lr) | np.isnan(lp)) & ((rr - lr) > 20) & ((rp - lp) > 20)
    ys = np.arange(H)
    def wyg(v):
        v = np.interp(ys, ys[ok], v[ok]); return ndimage.gaussian_filter1d(v, 25)
    lr, rr, lp, rp = map(wyg, (lr, rr, lp, rp))
    xp = (lp[:, None] + (gx - lr[:, None]) * ((rp - lp) / (rr - lr))[:, None]).astype(np.float32)
    mx = cv2.remap(mx, xp, gy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    my = cv2.remap(my, xp, gy, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
wy = war(wyp); cv2.imwrite(sys.argv[4], wy)
mw = war(mz * 255) > 128
mwd = war(DZIURY.astype(np.uint8) * 255) > 128                           # prześwity po wpasowaniu; białka oczu (kaskada) nie są prześwitem
for ox, oy, ow, oh in OCZY:
    mwd[max(int(oy - 0.3 * oh), 0):int(oy + 1.3 * oh), max(int(ox - 0.3 * ow), 0):int(ox + 1.3 * ow)] = False
odl = cv2.distanceTransform((mw & ~mwd).astype(np.uint8), cv2.DIST_L2, 5)   # px od krawędzi postaci/prześwitu na zdjęciu (0 = poza, tam TRELLIS)
cv2.imwrite(sys.argv[4].replace(".png", "_odl.png"), np.clip(odl, 0, 255).astype(np.uint8))
iou = (mw & (mr > 0)).sum() / (mw | (mr > 0)).sum()
print("@@", json.dumps({"skala": round(float(s), 4), "ecc_sylwetka": None if cc is None else round(float(cc), 3), "glowa": glowa, "twarz": twarz, "iou": round(float(iou), 3),
                        "przeswity": {"obszary": int(PRZESWITY), "px_po_wpasowaniu": int(mwd.sum())}}))
if len(sys.argv) > 5 and sys.argv[5].endswith(".jpg"):
    a = cv2.resize(wzrgb, (1000, 1000)); b = cv2.resize(wy, (1000, 1000))
    m3 = cv2.resize(((mw ^ (mr > 0)) * 255).astype(np.uint8), (1000, 1000))
    cv2.imwrite(sys.argv[5], np.hstack([a, b, cv2.addWeighted(a, 0.5, b, 0.5, 0), cv2.cvtColor(m3, cv2.COLOR_GRAY2BGR)]))
