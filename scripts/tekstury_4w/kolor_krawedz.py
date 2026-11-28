"""Krok 1 metody autora (1.11.2026): dopasowanie BARWY I ODCIENIA grafik widoków do przodu – jedna korekta na cały widok
(3 liczby: stosunek jasności L oraz przesunięcia a, b w Lab), zmierzona na pasie 8–60 px (4k) przy TEJ krawędzi sylwetki, którą
widok dzieli z przodem: profil lewy (kamera +X = lewy bok postaci) <-> prawa krawędź przodu, profil prawy <-> lewa krawędź przodu,
góra/dół (dół obrazu = przód postaci) <-> górna/dolna krawędź przodu, tył <-> obie boczne krawędzie. Żaden piksel nie zmienia
położenia. Przód = wzorzec, bez zmian.

    kolor_krawedz.py <katalog_postaci> <ID>          (zdjęcia <stem>_4k.png i <stem>_wyp.png; wynik <stem>_kolor.png,
                                                     podglad_kolor.jpg, kolor_krawedz.json)
"""
import json
import sys
from pathlib import Path

import cv2
import numpy as np
from scipy import ndimage

K = Path(sys.argv[1]); ID = sys.argv[2]
PAS = (8, 60)
dop = json.loads((K / "dopasowanie.json").read_text()) if (K / "dopasowanie.json").exists() else {"widoki": {}}
WIDOKI = ["przod", "profil_lewy", "profil_prawy", "gora", "dol", "tyl"]


def zrodlo(v):
    z = dop["widoki"].get(v, {}).get("zrodlo")
    if z:
        return Path(z).stem
    return {"przod": f"{ID}_przod", "tyl": f"{ID}_tyl"}.get(v, f"{v}_qwen")


def sylwetka(stem):
    org = cv2.imread(str(K / f"{stem}_4k.png")); bg = np.median(org[:200, :200].reshape(-1, 3), 0)
    jasne = np.abs(org.astype(int) - bg).sum(2) < 60
    lab, _ = ndimage.label(jasne); brzeg = np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))
    post = ~np.isin(lab, brzeg[brzeg > 0]); lab, n = ndimage.label(post)
    return lab == 1 + int(np.argmax(ndimage.sum(post, lab, range(1, n + 1))))


def pas_krawedzi(post, strona):
    """Pas 8–60 px od krawędzi sylwetki po wskazanej stronie: lewo/prawo (po wierszach), gora/dol (po kolumnach), boki = lewo+prawo."""
    if strona == "boki":
        return pas_krawedzi(post, "lewo") | pas_krawedzi(post, "prawo")
    m = post if strona in ("lewo", "prawo") else post.T
    n = m.shape[1]; idx = np.arange(n)[None, :]
    ma = m.any(1)
    if strona in ("lewo", "gora"):
        pierw = np.argmax(m, 1)[:, None]; pas = (idx >= pierw + PAS[0]) & (idx <= pierw + PAS[1])
    else:
        ost = (n - 1 - np.argmax(m[:, ::-1], 1))[:, None]; pas = (idx <= ost - PAS[0]) & (idx >= ost - PAS[1])
    pas &= m & ma[:, None]
    return pas if strona in ("lewo", "prawo") else pas.T


STRONY = {"profil_lewy": ("lewo", "prawo"), "profil_prawy": ("prawo", "lewo"), "gora": ("dol", "gora"), "dol": ("dol", "dol"), "tyl": ("boki", "boki")}   # (strona widoku, strona przodu)


def lab(img):
    return cv2.cvtColor(img.astype(np.float32) / 255, cv2.COLOR_BGR2LAB)


wyp = {v: cv2.imread(str(K / f"{zrodlo(v)}_wyp.png")) for v in WIDOKI}
syl = {v: sylwetka(zrodlo(v)) for v in WIDOKI}
pasy = {v: pas_krawedzi(syl[v], STRONY[v][0]) for v in WIDOKI[1:]}
pas_przodu = {v: pas_krawedzi(syl["przod"], STRONY[v][1]) for v in WIDOKI[1:]}
LAB = {v: lab(wyp[v]) for v in WIDOKI}


def mediany_linii(L, pas, syl_, pion, N=400):
    """Mediana Lab pasa w N pasmach po względnym położeniu w ramce sylwetki (pion: wiersze 0–1 od góry; inaczej kolumny
    0–1 od lewej) – obrazy różnych rozmiarów i skal zestawiane po tym samym ułamku wysokości/szerokości postaci. NaN gdy < 20 px."""
    if not pion:
        L, pas, syl_ = L.transpose(1, 0, 2), pas.T, syl_.T
    linie = np.flatnonzero(syl_.any(1)); l0, l1 = linie.min(), linie.max()
    wy = np.full((N, 3), np.nan)
    for k in range(N):
        i0, i1 = l0 + int((l1 - l0) * k / N), l0 + int((l1 - l0) * (k + 1) / N) + 1
        m_ = pas[i0:i1]
        if m_.sum() >= 20:
            wy[k] = np.median(L[i0:i1][m_], 0)
    return wy


# ta sama wysokość (profile, tył: wiersze) / ta sama kolumna (góra, dół) po obu stronach szwu – ten sam fragment postaci;
# korekta = mediana po liniach ze stosunku L i różnic a, b (linie z innym materiałem nie decydują)
med, med_przodu, LINIE = {}, {}, {}
for v in WIDOKI[1:]:
    pion = v in ("profil_lewy", "profil_prawy", "tyl")
    a_ = mediany_linii(LAB[v], pasy[v], syl[v], pion); b_ = mediany_linii(LAB["przod"], pas_przodu[v], syl["przod"], pion)
    ok = ~np.isnan(a_[:, 0]) & ~np.isnan(b_[:, 0]); LINIE[v] = int(ok.sum())
    if ok.sum() < 30:
        med[v] = np.array([1.0, 0.0, 0.0]); med_przodu[v] = np.array([1.0, 0.0, 0.0]); continue
    sL = np.median(b_[ok, 0] / np.maximum(a_[ok, 0], 1e-3)); dab = np.median(b_[ok, 1:] - a_[ok, 1:], 0)
    med[v] = np.array([1.0, 0.0, 0.0]); med_przodu[v] = np.array([sL, dab[0], dab[1]])   # zapis tak, by niżej wyszło sL, da, db
R = {"id": ID, "pas_px": PAS, "wzorzec": "przod", "widoki": {}}
wyniki = {"przod": wyp["przod"]}
for v in WIDOKI[1:]:
    L = LAB[v].copy(); sL = float(med_przodu[v][0]); da, db = (med_przodu[v][1:]).astype(float)
    L[..., 0] = np.clip(L[..., 0] * sL, 0, 100); L[..., 1] += da; L[..., 2] += db
    wy = np.clip(cv2.cvtColor(L, cv2.COLOR_LAB2BGR) * 255, 0, 255).astype(np.uint8)
    cv2.imwrite(str(K / f"{zrodlo(v)}_kolor.png"), wy); wyniki[v] = wy
    R["widoki"][v] = {"zrodlo": zrodlo(v) + "_wyp.png", "piksele_pasa": int(pasy[v].sum()), "jasnosc_x": round(sL, 3), "barwa_a": round(da, 2), "barwa_b": round(db, 2),
                      "strony": STRONY[v], "linie_porownane": LINIE[v]}
(K / "kolor_krawedz.json").write_text(json.dumps(R, ensure_ascii=False, indent=1))
# podgląd: wiersz na widok: przód (wzorzec) | widok przed | widok po, pas krawędzi zaznaczony na „przed”
H = 420
def kafel(img, tekst, pas=None, syl_=None):
    im = img.copy()
    if syl_ is not None:
        im[~syl_] = 255
    if pas is not None:
        im[pas] = (0.5 * im[pas] + [0, 0, 127]).astype(np.uint8)
    im = cv2.resize(im, (int(im.shape[1] * H / im.shape[0]), H))
    cv2.putText(im, tekst, (8, 26), cv2.FONT_HERSHEY_SIMPLEX, 0.75, (0, 0, 255), 2); return im
wiersze = []
for v in WIDOKI[1:]:
    w = R["widoki"][v]; row = np.hstack([kafel(wyp["przod"], f"{ID} przod (wzorzec)", pas_przodu[v], syl["przod"]), kafel(wyp[v], f"{v} przed", pasy[v], syl[v]),
                                          kafel(wyniki[v], f"{v} po: L x{w['jasnosc_x']} a{w['barwa_a']:+} b{w['barwa_b']:+}", None, syl[v])])
    wiersze.append(row)
W = max(r.shape[1] for r in wiersze)
cv2.imwrite(str(K / "podglad_kolor.jpg"), np.vstack([np.pad(r, ((0, 0), (0, W - r.shape[1]), (0, 0)), constant_values=128) for r in wiersze]), [cv2.IMWRITE_JPEG_QUALITY, 85])
print("@@", json.dumps({"id": ID, **{v: [w["jasnosc_x"], w["barwa_a"], w["barwa_b"], w["linie_porownane"]] for v, w in R["widoki"].items()}}))
