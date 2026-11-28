"""Test 12 (27.11.2026, autor): jak test 11, ale każdy przedmiot podzielony na 2–3 materiały (k-średnie w Lab na przodzie i na profilu,
osobno), łączone w pary wg kolejności jasności (najciemniejszy z najciemniejszym…); materiał < 12 % przedmiotu -> mniej materiałów.
Każdy materiał: własna jasność ×, nasycenie ×, barwa +, krzywa tonów i siła detali. Pola korekty wygładzone słabiej (sigma 0,5 % wysokości),
żeby materiały w jednym przedmiocie (np. ciemna suknia i jasny fartuch) się nie mieszały.

Test 11 (27.11.2026, autor: „za szare, zielony szarozielony, skóra prawie biała”): jak test 8, ale barwa każdego przedmiotu
z mnożnikiem nasycenia (mediana chromy przód / profil, 0,7–2,5) i przesunięciem odcienia, zamiast samego przesunięcia.

Test 8 (27.11.2026, autor: „nadal wychodzą za jasne”): jak test 7c, ale jasność każdego przedmiotu dopasowana w całym zakresie –
krzywa tonów z kwantyli 5/25/50/75/95 % (warstwa koloru profilu -> przód), żeby cienie były tak ciemne jak na przodzie; góra, suknia
i spódnica połączone w jeden przedmiot „stroj” (SegFormer różnie nazywał ten sam strój na przodzie i z boku).

Dopasowanie koloru profili do przodu po przedmiotach (test 6, pomysł autora 27.11.2026).

Podział na przedmioty: SegFormer B2 clothes (tools/segformer_b2_clothes, mattmdjaga/segformer_b2_clothes, ~110 MB) na przodzie i na
każdym profilu: nakrycie głowy, włosy, góra (kurtka/tunika), suknia, spódnica, spodnie, pasek, buty, skóra (twarz, ręce, nogi),
torba, szal – tylko w obrębie sylwetki. Para = ten sam przedmiot na przodzie i na profilu (każdy >= 0,5 % sylwetki), kolor = mediana
Lab po zwężeniu maski (bez krawędzi). Przód = wzorzec (oryginał), tył bez zmian.

Dwie korekty obok siebie:
  a) jedna na cały widok – z par przedmiotów (waga = mniejsze pole): jasność × (ważona mediana ilorazów L), nasycenie ×
     (ważona mediana ilorazów chromy), barwa a/b + (ważona mediana różnic); jasność 0,6–1,7, nasycenie 0,6–2,0
  b) po przedmiocie – każdy przedmiot dostaje własną korektę (jasność ×, barwa a/b +) na swoim obszarze, piksele bez pary – korekta a);
     pola korekty wygładzone (sigma 1,5 % wysokości sylwetki) – miękkie przejścia na granicach
  c) jak b), ale korekta tylko na warstwie koloru (L rozmyte, sigma 0,4 % wysokości sylwetki); warstwa szczegółów (L − rozmyte) nie jest
     ściskana mnożnikiem jasności, tylko skalowana tak, żeby każdy przedmiot miał tyle szczegółów co na przodzie (odch. std. warstwy
     szczegółów przód / profil, 0,8–2,5; test 7, autor 27.11.2026: upscale potrzebuje własnych detali zdjęcia)
Żaden piksel nie zmienia położenia, tło bez zmian.

    envs/trellis2/bin/python scripts/proces/kolor_materialy.py <wyjscie> <katalog_4widoki> <katalog_przod_tyl> ID ...
Wynik w <wyjscie>/: <ID>.png (zestawienie), <ID>_<widok>_kolor_a.png / _kolor_b.png, <ID>_podzial_<widok>.png, wyniki.json
"""
import sys as _sys_sc, pathlib as _pl_sc; _sys_sc.path.insert(0, str(_pl_sc.Path(__file__).resolve().parents[2])); from sciezki import sciezka  # noqa: E402,E401 – ścieżki: configs/sciezki.json (UI ⚙ Ścieżki)
import json
import os
import sys
from pathlib import Path

import cv2
import numpy as np
import torch
from scipy import ndimage
from transformers import AutoImageProcessor, SegformerForSemanticSegmentation

# tryb programu (karta postaci, autor 27.11.2026 – test 12 do programu):
#   kolor_materialy.py --program <wyjscie> <ID> <przod.png> <tyl.png> <profil_lewy.png> <profil_prawy.png>
#   -> <wyjscie>/<ID>_profil_lewy_qwen_kolor.png, <ID>_profil_prawy_qwen_kolor.png, porownanie.png (przód | tył | lewy | prawy), korekta.json
PROGRAM = sys.argv[1] == "--program"
if PROGRAM:
    WYJ, IDS = Path(sys.argv[2]), [sys.argv[3]]
    PLIKI = dict(zip(("przod", "tyl", "profil_lewy", "profil_prawy"), (Path(x) for x in sys.argv[4:8]))); K4 = ZR = Path("/nieuzywane")
else:
    WYJ, K4, ZR = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]); IDS = sys.argv[4:]; PLIKI = {}
WYJ.mkdir(parents=True, exist_ok=True)
MODEL = sciezka("wagi_segformer", wymagana=True)
PRZEDMIOTY = {"czapka": [1], "wlosy": [2], "stroj": [4, 5, 7], "spodnie": [6], "pasek": [8],
              "buty": [9, 10], "skora": [11, 12, 13, 14, 15], "torba": [16], "szal": [17]}
KOLORY = {"czapka": (0, 140, 255), "wlosy": (0, 220, 255), "stroj": (255, 80, 0), "spodnie": (0, 180, 0), "pasek": (40, 40, 160), "buty": (255, 0, 0), "skora": (120, 170, 255), "torba": (0, 100, 100), "szal": (160, 160, 0)}
MIN_UDZ = 0.005
dev = "cuda" if torch.cuda.is_available() else "cpu"
proc = AutoImageProcessor.from_pretrained(MODEL); net = SegformerForSemanticSegmentation.from_pretrained(MODEL).to(dev).eval()


def postac(img):
    bg = np.median(np.concatenate([img[:30, :30], img[:30, -30:]]).reshape(-1, 3), 0)
    jasne = np.abs(img.astype(int) - bg).sum(2) < 60
    lab, _ = ndimage.label(jasne); brzeg = np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))
    p = ~np.isin(lab, brzeg[brzeg > 0]); lab, n = ndimage.label(p)
    return lab == 1 + int(np.argmax(ndimage.sum(p, lab, range(1, n + 1)))) if n else p


def podzial(img, m):
    """Mapa etykiet SegFormera w rozmiarze obrazu (kadr na sylwetkę, żeby postać była duża), tylko w sylwetce."""
    ys, xs = np.nonzero(m); y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    py, px = int(0.03 * (y1 - y0)), int(0.03 * (y1 - y0))
    y0, y1, x0, x1 = max(0, y0 - py), min(img.shape[0], y1 + py), max(0, x0 - px), min(img.shape[1], x1 + px)
    kad = cv2.cvtColor(img[y0:y1, x0:x1], cv2.COLOR_BGR2RGB)
    with torch.no_grad():
        we = proc(images=kad, return_tensors="pt").to(dev); lo = net(**we).logits
        lo = torch.nn.functional.interpolate(lo, size=kad.shape[:2], mode="bilinear", align_corners=False)
    et = np.zeros(m.shape, np.int32); et[y0:y1, x0:x1] = lo.argmax(1)[0].cpu().numpy()
    et[~m] = 0
    return et


def lab(img):
    return cv2.cvtColor(img.astype(np.float32) / 255, cv2.COLOR_BGR2LAB)


def do_bgr(L):
    return np.clip(cv2.cvtColor(L.astype(np.float32), cv2.COLOR_LAB2BGR) * 255, 0, 255).astype(np.uint8)


def maski(et, m):
    wyn = {}
    for n, ids in PRZEDMIOTY.items():
        mk = np.isin(et, ids)
        if mk.sum() >= MIN_UDZ * m.sum():
            e = ndimage.binary_erosion(mk, iterations=3); wyn[n] = (mk, e if e.sum() > 50 else mk)
    return wyn


def materialy(n, LP, mp, LV, mv):
    """[(klucz, (przód pełna, przód zwężona), (profil pełna, profil zwężona))] – podział przedmiotu na materiały wg jasności i barwy."""
    for k in (3, 2):
        cv2.setRNGSeed(0)                       # powtarzalny wynik k-średnich niezależnie od kolejności wywołań
        X, Y = LP[mp[1]].astype(np.float32), LV[mv[1]].astype(np.float32)
        if len(X) < 300 * k or len(Y) < 300 * k:
            continue
        kr = (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 30, 0.5)
        _, ep, cp = cv2.kmeans(X[np.random.RandomState(0).choice(len(X), min(len(X), 40000), replace=False)], k, None, kr, 3, cv2.KMEANS_PP_CENTERS)
        _, ev, cv = cv2.kmeans(Y[np.random.RandomState(0).choice(len(Y), min(len(Y), 40000), replace=False)], k, None, kr, 3, cv2.KMEANS_PP_CENTERS)
        cp, cv = cp[np.argsort(cp[:, 0])], cv[np.argsort(cv[:, 0])]
        def przypisz(L, mk, c):
            et = np.full(mk.shape, -1, np.int32); px = L[mk]
            et[mk] = np.argmin(((px[:, None, :] - c[None]) ** 2).sum(2), 1); return et
        etp, etv = przypisz(LP, mp[0], cp), przypisz(LV, mv[0], cv)
        udz_p = np.bincount(etp[mp[1]], minlength=k) / mp[1].sum(); udz_v = np.bincount(etv[mv[1]], minlength=k) / mv[1].sum()
        if udz_p.min() < 0.12 or udz_v.min() < 0.12:
            continue
        return [(f"{n}#{i}", (etp == i, (etp == i) & mp[1]), (etv == i, (etv == i) & mv[1])) for i in range(k)]
    return [(n, mp, mv)]


def wmed(x, w):
    o = np.argsort(x); x, w = np.asarray(x)[o], np.asarray(w)[o]; c = np.cumsum(w)
    return float(x[np.searchsorted(c, c[-1] / 2)])


def zrodlo(ID, s):
    if PLIKI:
        return PLIKI[s]
    d = ZR / ID; sl = ID.lower().replace("-", "_")
    for p in (d / f"{sl}_{s}.png", d / "zdjecia_referencyjne" / f"{ID}_{s}.png", d / "oryginal_widoki" / f"{sl}_{s}.png"):
        if p.exists():
            return p


def nakladka(img, et, H=640, opis=""):
    kol = np.zeros_like(img)
    for n, ids in PRZEDMIOTY.items():
        kol[np.isin(et, ids)] = KOLORY[n]
    im = np.where((et > 0)[..., None], (0.45 * img + 0.55 * kol).astype(np.uint8), img)
    return kafel(im, opis, H)


def kafel(img, opis, H=640):
    im = cv2.resize(img, (round(img.shape[1] * H / img.shape[0]), H), interpolation=cv2.INTER_AREA)
    pas = np.full((36, im.shape[1], 3), 255, np.uint8); cv2.putText(pas, opis, (6, 25), cv2.FONT_HERSHEY_SIMPLEX, 0.62, (0, 0, 0), 2)
    return np.vstack([pas, im])


def paski(pary, szer):
    """pary: [(przedmiot, przód Lab, profil Lab)] -> pasek: nazwa + kwadrat przód | kwadrat profil."""
    wys = 26 * max(1, len(pary)) + 8; p = np.full((wys, szer, 3), 255, np.uint8)
    for k, (n, a, b) in enumerate(pary):
        y = 4 + 26 * k
        for j, c in enumerate((a, b)):
            bgr = do_bgr(np.array(c, np.float32).reshape(1, 1, 3))[0, 0]
            cv2.rectangle(p, (6 + 26 * j, y), (28 + 26 * j, y + 22), tuple(int(v) for v in bgr), -1); cv2.rectangle(p, (6 + 26 * j, y), (28 + 26 * j, y + 22), (0, 0, 0), 1)
        cv2.rectangle(p, (60, y + 4), (74, y + 18), KOLORY[n.split("#")[0]], -1)
        cv2.putText(p, f"{n}  (przod | profil)", (80, y + 17), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 0), 1)
    return p


wszystko = {}; WYNIK_PROG = {}
for ID in IDS:
    sl = ID.lower().replace("-", "_"); Q = K4 / sl / "qwen_boki"
    P = cv2.imread(str(zrodlo(ID, "przod"))); T = cv2.imread(str(zrodlo(ID, "tyl"))); MP = postac(P); LP = lab(P); EP = podzial(P, MP)
    _y = np.nonzero(MP.any(1))[0]; DP = LP[..., 0] - cv2.GaussianBlur(LP[..., 0], (0, 0), 0.004 * (_y.max() - _y.min()))
    MKP = maski(EP, MP); R = {"id": ID, "przod_przedmioty": sorted(MKP), "widoki": {}}
    if not PROGRAM:
        cv2.imwrite(str(WYJ / f"{ID}_podzial_przod.png"), nakladka(P, EP, P.shape[0]))
    rz_c = []; rz_seg, rz_a, rz_b = [nakladka(P, EP, opis=f"{ID} przod: podzial"), kafel(T, "tyl")], [], []
    for v in ("profil_lewy", "profil_prawy"):
        V = cv2.imread(str(PLIKI.get(v) or Q / f"{v}_qwen_ok.png")); MV = postac(V); LV = lab(V); EV = podzial(V, MV); MKV = maski(EV, MV)
        if not PROGRAM:
            cv2.imwrite(str(WYJ / f"{ID}_podzial_{v}.png"), nakladka(V, EV, V.shape[0]))
        pary = []
        for n in sorted(set(MKP) & set(MKV)):
            a, b = np.median(LP[MKP[n][1]], 0), np.median(LV[MKV[n][1]], 0)
            w = min(MKP[n][0].sum() / MP.sum(), MKV[n][0].sum() / MV.sum()); pary.append((n, a, b, w))
        # test 12: przedmioty -> materiały
        MKPx, MKVx, pary_m = {}, {}, []
        for n, *_ in pary:
            for km, mp_, mv_ in materialy(n, LP, MKP[n], LV, MKV[n]):
                if mp_[1].sum() < 30 or mv_[1].sum() < 30:
                    continue
                MKPx[km], MKVx[km] = mp_, mv_
                pary_m.append((km, np.median(LP[mp_[1]], 0), np.median(LV[mv_[1]], 0), min(mp_[0].sum() / MP.sum(), mv_[0].sum() / MV.sum())))
        pary = pary_m
        Wa = V.copy(); Wb = V.copy(); Wc = V.copy(); info = {"przedmioty": [p[0] for p in pary]}
        if pary:
            X = np.array([p[2] for p in pary]); Y = np.array([p[1] for p in pary]); w = np.array([p[3] for p in pary])
            gL = float(np.clip(wmed(Y[:, 0] / np.maximum(X[:, 0], 1), w), 0.6, 1.7))
            cx, cy = np.linalg.norm(X[:, 1:], axis=1), np.linalg.norm(Y[:, 1:], axis=1)
            gC = float(np.clip(wmed(cy / np.maximum(cx, 1), w), 0.6, 2.0))
            da, db = wmed(Y[:, 1] - gC * X[:, 1], w), wmed(Y[:, 2] - gC * X[:, 2], w)
            A_ = LV.copy(); A_[..., 0] = np.clip(gL * LV[..., 0], 0, 100); A_[..., 1] = gC * LV[..., 1] + da; A_[..., 2] = gC * LV[..., 2] + db
            Wa[MV] = do_bgr(A_)[MV]
            # b) po przedmiocie: pola korekty (L ×, a +, b +) na obszarach przedmiotów, reszta = a), wygładzone w sylwetce
            ys = np.nonzero(MV.any(1))[0]; sig = 0.005 * (ys.max() - ys.min())
            # test 11: pola korekty po przedmiocie – jasność ×, nasycenie × (chroma przód / profil), barwa a/b + (po nasyceniu); reszta = a)
            pole = np.zeros(MV.shape + (4,), np.float32); pole[...] = (gL, gC, da, db); nasyc = {}
            for n, a, b, _ in pary:
                mk = MKVx[n][0]; e_p, e_v = MKPx[n][1], MKVx[n][1]; g = float(np.clip(a[0] / max(b[0], 1), 0.6, 1.7))
                cp_, cv_ = np.median(np.linalg.norm(LP[e_p][:, 1:], axis=1)), np.median(np.linalg.norm(LV[e_v][:, 1:], axis=1))
                gc = float(np.clip(cp_ / max(cv_, 1), 0.7, 2.5)); nasyc[n] = round(gc, 2)
                pole[mk] = (g, gc, a[1] - gc * b[1], a[2] - gc * b[2])
            wm = cv2.GaussianBlur(MV.astype(np.float32), (0, 0), sig)
            gl = np.dstack([cv2.GaussianBlur(pole[..., k] * MV, (0, 0), sig) for k in range(4)]) / np.maximum(wm, 1e-3)[..., None]
            B_ = LV.copy(); B_[..., 0] = np.clip(gl[..., 0] * LV[..., 0], 0, 100); B_[..., 1] = gl[..., 1] * LV[..., 1] + gl[..., 2]; B_[..., 2] = gl[..., 1] * LV[..., 2] + gl[..., 3]
            info['nasycenie_materialow'] = nasyc
            Wb[MV] = do_bgr(B_)[MV]
            # c) warstwa koloru + warstwa szczegółów dopasowana do przodu po przedmiocie
            sd = 0.004 * (ys.max() - ys.min()); Lb = cv2.GaussianBlur(LV[..., 0], (0, 0), sd); DV = LV[..., 0] - Lb
            kd = np.ones(MV.shape, np.float32); szcz = {}
            for n, *_ in pary:
                k_ = float(np.clip(DP[MKPx[n][1]].std() / max(DV[MKVx[n][1]].std(), 1e-3), 0.8, 2.5)); kd[MKVx[n][0]] = k_; szcz[n] = round(k_, 2)
            kd = cv2.GaussianBlur(kd * MV, (0, 0), sig) / np.maximum(wm, 1e-3)
            # test 8: krzywa tonów po przedmiocie (kwantyle warstwy koloru), wagi przedmiotów wygładzone; reszta – krzywa ze wszystkich par
            LbP = cv2.GaussianBlur(LP[..., 0], (0, 0), 0.004 * (_y.max() - _y.min())); QQ = [5, 25, 50, 75, 95]
            def krzywa(xs, ys_):
                qx, qy = np.percentile(xs, QQ), np.percentile(ys_, QQ); qx = np.maximum.accumulate(qx + np.arange(5) * 1e-3)
                return lambda v: np.interp(v, qx, qy, left=None, right=None) + np.where(v < qx[0], v - qx[0], 0) + np.where(v > qx[-1], v - qx[-1], 0)
            wsz_x = np.concatenate([Lb[MKVx[n][1]] for n, *_ in pary]); wsz_y = np.concatenate([LbP[MKPx[n][1]] for n, *_ in pary])
            suma = np.zeros(MV.shape, np.float32); wynik = np.zeros(MV.shape, np.float32)
            for n, *_ in pary:
                w_ = cv2.GaussianBlur(MKVx[n][0].astype(np.float32), (0, 0), sig); f = krzywa(Lb[MKVx[n][1]], LbP[MKPx[n][1]])
                wynik += w_ * f(Lb); suma += w_
            w0 = np.clip(1 - suma, 0, None); wynik += w0 * krzywa(wsz_x, wsz_y)(Lb); suma += w0
            C_ = B_.copy(); C_[..., 0] = np.clip(wynik / np.maximum(suma, 1e-3) + kd * DV, 0, 100)
            Wc[MV] = do_bgr(C_)[MV]; info["detale_x"] = szcz
            dE = lambda Z: float(np.mean([np.linalg.norm(np.median(Z[MKVx[n][1]], 0) - a) for n, a, _, _ in pary]))
            info.update(jasnosc_x=round(gL, 3), nasycenie_x=round(gC, 3), barwa_a=round(da, 2), barwa_b=round(db, 2),
                        dE_przed=round(dE(LV), 1), dE_po_a=round(dE(lab(Wa)), 1), dE_po_b=round(dE(lab(Wb)), 1), dE_po_c=round(dE(lab(Wc)), 1),
                        pary={n: {"przod": np.round(a, 1).tolist(), "profil": np.round(b, 1).tolist(), "waga": round(w_, 4)} for n, a, b, w_ in pary})
        if PROGRAM:
            cv2.imwrite(str(WYJ / f"{ID}_{v}_qwen_kolor.png"), Wc); WYNIK_PROG[v] = Wc
        else:
            cv2.imwrite(str(WYJ / f"{ID}_{v}_kolor_a.png"), Wa); cv2.imwrite(str(WYJ / f"{ID}_{v}_kolor_b.png"), Wb); cv2.imwrite(str(WYJ / f"{ID}_{v}_kolor_c.png"), Wc)
        R["widoki"][v] = info
        seg = nakladka(V, EV, opis=f"{v}: podzial, dE {info.get('dE_przed', '-')}")
        rz_seg.append(np.vstack([seg, paski([(n, a, b) for n, a, b, _ in pary], seg.shape[1])]) if pary else seg)
        rz_a.append(kafel(Wa, f"{v} a) jedna korekta, dE {info.get('dE_po_a', '-')}"))
        rz_b.append(kafel(Wb, f"{v} b) po przedmiotach, dE {info.get('dE_po_b', '-')}"))
        rz_c.append(kafel(Wc, f"{v} c) b + detale jak na przodzie, dE {info.get('dE_po_c', '-')}"))
    H = max(x.shape[0] for x in rz_seg)
    rz1 = np.hstack([np.pad(x, ((0, H - x.shape[0]), (0, 0), (0, 0)), constant_values=255) for x in rz_seg])
    rz2 = np.hstack([kafel(P, "przod (wzorzec)")] + rz_a); rz3 = np.hstack([kafel(P, "przod (wzorzec)")] + rz_b); rz4 = np.hstack([kafel(P, "przod (wzorzec)")] + rz_c)
    Wd = max(r.shape[1] for r in (rz1, rz2, rz3, rz4)); pad = lambda r: np.pad(r, ((0, 0), (0, Wd - r.shape[1]), (0, 0)), constant_values=255)
    nag = np.full((56, Wd, 3), 255, np.uint8)
    cv2.putText(nag, f"{ID}  test 12: materialy w przedmiotach + detale + krzywa tonow + nasycenie", (8, 40), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 0, 200), 2)
    if PROGRAM:                                  # stały układ porównania: przód | tył | profil lewy | profil prawy (po korekcie)
        def _k(im, H=1024, SZ=896):
            k = cv2.resize(im, (round(im.shape[1] * H / im.shape[0]), H), interpolation=cv2.INTER_AREA); o = np.full((H, SZ, 3), 255, np.uint8); x = (SZ - k.shape[1]) // 2
            o[:, max(x, 0):max(x, 0) + min(k.shape[1], SZ)] = k[:, max(-x, 0):max(-x, 0) + min(k.shape[1], SZ)]; return o
        r = np.hstack([_k(P), _k(T), _k(WYNIK_PROG["profil_lewy"]), _k(WYNIK_PROG["profil_prawy"])])
        pas = np.full((60, r.shape[1], 3), 255, np.uint8)
        cv2.putText(pas, f"{ID}   kolory po materialach: przod | tyl | profil lewy | profil prawy", (10, 42), cv2.FONT_HERSHEY_SIMPLEX, 1.2, (0, 0, 200), 2)
        cv2.imwrite(str(WYJ / "porownanie.png"), np.vstack([pas, r]))
        (WYJ / "korekta.json").write_text(json.dumps({"metoda": "materialy", **R}, ensure_ascii=False, indent=1))
    else:
        cv2.imwrite(str(WYJ / f"{ID}.png"), np.vstack([nag, pad(rz1), pad(rz2), pad(rz3), pad(rz4)]))
    wszystko[ID] = R
    print(ID, json.dumps({v: {k: w.get(k) for k in ("dE_przed", "dE_po_b", "dE_po_c", "detale_x")} for v, w in R["widoki"].items()}, ensure_ascii=False), flush=True)
if not PROGRAM:
    (WYJ / "wyniki.json").write_text(json.dumps(wszystko, ensure_ascii=False, indent=1))
print("KONIEC_KOLORU", flush=True)
