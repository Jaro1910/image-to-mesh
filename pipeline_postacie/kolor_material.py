"""Dopasowanie koloru widoków do przodu po JEDNYM materiale (autor 1.11.2026): wycinek tego samego materiału (np. sukni) na
przodzie i na widoku ma po korekcie pasować kolorystycznie, a korekta (3 liczby: jasność ×, barwa a, barwa b w Lab) nakłada się
na całą postać na zdjęciu widoku; tło zostaje oryginalne. Żaden piksel nie zmienia położenia. Przód = wzorzec. TYŁ BEZ ZMIAN (autor: przód i tył
generowane razem w jednym obrazie, kolory zgodne) – korygowane tylko profile, góra i dół.

Materiał: największy obszar jednej barwy na przodzie (grupowanie barwy a,b w sylwetce, bez skóry twarzy/rąk nie wykluczanej –
wygrywa największa powierzchnia, zwykle główna część stroju); na widoku brane piksele tej samej barwy (a, b w promieniu TOL).
Próbka = mediana Lab z tych pikseli po obu stronach (odpowiednik „10×10 px sukni” autora, ale na całej powierzchni materiału).

    kolor_material.py <katalog_postaci> <ID>      -> <stem>_kolor.png, podglad_kolor.jpg, kolor_material.json
"""
import json
import os
import sys
from pathlib import Path

import cv2
import numpy as np
from scipy import ndimage

K = Path(sys.argv[1]); ID = sys.argv[2]
TOL = 10.0           # promień w (0,5·L, a, b) uznawany za ten sam materiał
dop = json.loads((K / "dopasowanie.json").read_text()) if (K / "dopasowanie.json").exists() else {"widoki": {}}
GORA = []
WIDOKI = ["przod", "profil_lewy", "profil_prawy"] + GORA + ["tyl"]
KORYGOWANE = ["profil_lewy", "profil_prawy"] + GORA


def zrodlo(v):
    z = dop["widoki"].get(v, {}).get("zrodlo")
    return Path(z).stem if z else {"przod": f"{ID}_przod", "tyl": f"{ID}_tyl"}.get(v, f"{v}_qwen")


def postac(stem):
    org = cv2.imread(str(K / f"{stem}_4k.png")); bg = np.median(org[:200, :200].reshape(-1, 3), 0)
    jasne = np.abs(org.astype(int) - bg).sum(2) < 60
    lab, _ = ndimage.label(jasne); brzeg = np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))
    post = ~np.isin(lab, brzeg[brzeg > 0]); lab, n = ndimage.label(post)
    return lab == 1 + int(np.argmax(ndimage.sum(post, lab, range(1, n + 1))))


def sylwetka(stem):
    return ndimage.binary_erosion(postac(stem), iterations=12)


def lab(img):
    return cv2.cvtColor(img.astype(np.float32) / 255, cv2.COLOR_BGR2LAB)


IMG = {v: cv2.imread(str(K / f"{zrodlo(v)}_4k.png")) for v in WIDOKI}
SYL = {v: sylwetka(zrodlo(v)) for v in WIDOKI}
LAB = {v: lab(IMG[v]) for v in WIDOKI}
# materiały przodu: k-średnich w pełnym Lab (jasność z wagą 0,5, żeby ciemna spódnica i jasny fartuch były osobno, a ten sam
# materiał w cieniu nadal się łapał); kandydaci od największego. Na widoku materiał = zwarty obszar pikseli w promieniu TOL
# od środka grupy (po otwarciu morfologicznym), co najmniej 2 % sylwetki; dla każdego widoku brany największy materiał przodu,
# który na nim występuje (fartuch nie ma go z tyłu -> następny wspólny).
WL = 0.5
def cechy(L_):
    return np.c_[L_[..., 0].ravel() * WL, L_[..., 1].ravel(), L_[..., 2].ravel()].astype(np.float32)
P = cechy(LAB["przod"])[SYL["przod"].ravel()]
idx = np.random.RandomState(0).choice(len(P), min(len(P), 200000), replace=False)
_, lab_k, cent = cv2.kmeans(P[idx], 8, None, (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 50, 0.5), 3, cv2.KMEANS_PP_CENTERS)
licz = np.bincount(lab_k.ravel(), minlength=8); kolejnosc = list(np.argsort(-licz))
def material(v, c):
    m = SYL[v] & (np.linalg.norm(cechy(LAB[v]).reshape(LAB[v].shape[:2] + (3,)) - c, axis=2) <= TOL)
    m = ndimage.binary_opening(m, iterations=4)
    lab_, n = ndimage.label(m)
    if n == 0:
        return m
    pola = ndimage.sum(m, lab_, range(1, n + 1)); duze = np.flatnonzero(pola >= 0.3 * pola.max()) + 1   # główne płaty materiału
    return np.isin(lab_, duze)
MATP = {k: material("przod", cent[k]) for k in kolejnosc}
R = {"id": ID, "materialy_przod": [{"grupa": int(k), "Lab": [round(float(cent[k][0] / WL), 1), round(float(cent[k][1]), 1), round(float(cent[k][2]), 1)], "udzial": round(float(MATP[k].sum() / SYL["przod"].sum()), 3)} for k in kolejnosc], "widoki": {}}
WYN = {"przod": IMG["przod"]}; MAT = {"przod": MATP[kolejnosc[0]]}
for v in WIDOKI[1:]:
    if v not in KORYGOWANE:
        cv2.imwrite(str(K / f"{zrodlo(v)}_kolor.png"), IMG[v]); WYN[v] = IMG[v]; MAT[v] = np.zeros_like(SYL[v])
        R["widoki"][v] = {"bez_zmian": "tył generowany razem z przodem"}; continue
    wybor = None
    for k in kolejnosc:
        if MATP[k].sum() < 0.02 * SYL["przod"].sum():
            break
        m = material(v, cent[k])
        if m.sum() >= 0.02 * SYL[v].sum():
            wybor = (k, m); break
    if wybor is None:
        R["widoki"][v] = {"blad": "żaden materiał przodu nie występuje na widoku"}; WYN[v] = IMG[v]; MAT[v] = np.zeros_like(SYL[v])
        cv2.imwrite(str(K / f"{zrodlo(v)}_kolor.png"), IMG[v]); continue
    k, m = wybor; MAT[v] = m; mp = MATP[k]
    wz = np.median(LAB["przod"][mp], 0); pr = np.median(LAB[v][m], 0)
    sL = float(wz[0] / max(pr[0], 1e-3)); da, db = (wz[1:] - pr[1:]).astype(float)
    L = LAB[v].copy(); L[..., 0] = np.clip(L[..., 0] * sL, 0, 100); L[..., 1] += da; L[..., 2] += db
    wy = np.clip(cv2.cvtColor(L, cv2.COLOR_LAB2BGR) * 255, 0, 255).astype(np.uint8)
    tlo = ~postac(zrodlo(v)); wy[tlo] = IMG[v][tlo]      # maska: korekta tylko na postaci, tło zostaje oryginalne (autor 1.11.2026)
    po = np.median(lab(wy)[m], 0)
    cv2.imwrite(str(K / f"{zrodlo(v)}_kolor.png"), wy); WYN[v] = wy
    R["widoki"][v] = {"zrodlo": zrodlo(v) + "_4k.png", "material_grupa": int(k), "udzial_na_widoku": round(float(m.sum() / SYL[v].sum()), 3), "jasnosc_x": round(sL, 3), "barwa_a": round(da, 2), "barwa_b": round(db, 2),
                      "material_Lab_przod": np.round(wz, 1).tolist(), "material_Lab_przed": np.round(pr, 1).tolist(), "material_Lab_po": np.round(po, 1).tolist()}
(K / "kolor_material.json").write_text(json.dumps(R, ensure_ascii=False, indent=1))
H = 420
def kafel(img, tekst, syl_, mat=None):
    im = img.copy(); im[~syl_ & ~ndimage.binary_dilation(syl_, iterations=12)] = 255
    if mat is not None:
        im[mat] = (0.6 * im[mat] + [0, 0, 102]).astype(np.uint8)
    im = cv2.resize(im, (int(im.shape[1] * H / im.shape[0]), H))
    cv2.putText(im, tekst, (8, 26), cv2.FONT_HERSHEY_SIMPLEX, 0.75, (0, 0, 255), 2); return im
wiersze = []
for v in KORYGOWANE:
    w = R["widoki"][v]; t = f"{v} po: L x{w['jasnosc_x']} a{w['barwa_a']:+} b{w['barwa_b']:+}" if "jasnosc_x" in w else f"{v}: {w['blad']}"
    mp = MATP[w["material_grupa"]] if "material_grupa" in w else np.zeros_like(SYL["przod"])
    wiersze.append(np.hstack([kafel(IMG["przod"], f"{ID} przod (wzorzec, material na czerwono)", SYL["przod"], mp), kafel(IMG[v], f"{v} przed (material)", SYL[v], MAT[v]), kafel(WYN[v], t, SYL[v])]))
W = max(r.shape[1] for r in wiersze)
cv2.imwrite(str(K / "podglad_kolor.jpg"), np.vstack([np.pad(r, ((0, 0), (0, W - r.shape[1]), (0, 0)), constant_values=128) for r in wiersze]), [cv2.IMWRITE_JPEG_QUALITY, 85])
print("@@", json.dumps({"id": ID, **{v: ([w["jasnosc_x"], w["barwa_a"], w["barwa_b"], "grupa", w["material_grupa"], "udzial", w["udzial_na_widoku"]] if "jasnosc_x" in w else w.get("blad", w.get("bez_zmian"))) for v, w in R["widoki"].items()}}))
