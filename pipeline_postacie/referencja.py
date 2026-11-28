"""Sklejka przód + tył (referencja dla Qwena) z czystym, białym tłem. Oryginały w postacie_zatwierdzone bez zmian.
Tło = jasne piksele połączone z brzegiem kadru; zamknięte obszary wewnątrz postaci zostają.

    envs/trellis2/bin/python pipeline_postacie/referencja.py ID ...

Wynik: 05_tekstury/4widoki/<id>/qwen_boki/referencja_przod_tyl.png (1792×1024), 05_tekstury/referencje_do_zatwierdzenia.jpg
"""
import sys as _sys_sc, pathlib as _pl_sc; _sys_sc.path.insert(0, str(_pl_sc.Path(__file__).resolve().parents[1])); from sciezki import sciezka, CODE as KOD_PROGRAMU  # noqa: E402,E401 – ścieżki: configs/sciezki.json (UI ⚙ Ścieżki)
import sys
from pathlib import Path

import cv2
import numpy as np
from scipy import ndimage

OUT = Path(__import__("os").environ.get("PIPELINE_OUT") or str(sciezka("output_domyslny", wymagana=True)))   # folder output z programu (UI) albo domyślny
TOL = 22            # największa różnica od lokalnego tła na kanał, uznawana za tło


def czysc(o):
    jasne = (o.min(axis=2) > 205) & (o.max(axis=2).astype(int) - o.min(axis=2) < TOL)
    lab, _ = ndimage.label(jasne)
    brzeg = np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))
    maska = np.isin(lab, brzeg[brzeg > 0])
    # kreski i plamy na tle: wszystko, co nie styka się z postacią (największa spójna część, z marginesem 6 px)
    lab, n = ndimage.label(~maska)
    glowna = lab == 1 + int(np.argmax(ndimage.sum(~maska, lab, range(1, n + 1))))
    obok = np.unique(lab[ndimage.binary_dilation(glowna, iterations=6)])
    maska = ~np.isin(lab, obok[obok > 0])
    miekka = cv2.GaussianBlur(maska.astype(np.float32), (0, 0), 0.8)[..., None]
    return (o * (1 - miekka) + 255 * miekka).astype(np.uint8)


w = []
for ID in sys.argv[1:]:
    i = ID.lower().replace("-", "_"); Q = OUT / "05_tekstury" / "4widoki" / i / "qwen_boki"
    p = czysc(cv2.imread(str(OUT / "postacie_zatwierdzone" / f"{ID}_przod.png"), cv2.IMREAD_COLOR))
    t = czysc(cv2.imread(str(OUT / "postacie_zatwierdzone" / f"{ID}_tyl.png"), cv2.IMREAD_COLOR))
    m = np.hstack([p, t]); cv2.imwrite(str(Q / "referencja_przod_tyl.png"), m)
    k = []
    for n, o in ((f"{ID} obraz 1 render profil_lewy", cv2.imread(str(Q / "render_profil_lewy.png"), cv2.IMREAD_COLOR)),
                 (f"{ID} obraz 2 przod+tyl", m.copy())):
        g = 480 / o.shape[0]; c = cv2.resize(o, None, fx=g, fy=g, interpolation=cv2.INTER_AREA)
        cv2.putText(c, n, (6, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 255), 1); k.append(c)
    w.append(np.hstack(k))
if len(w) <= 5:
    cv2.imwrite(str(OUT / "05_tekstury" / "referencje_do_zatwierdzenia.jpg"), np.vstack(w), [cv2.IMWRITE_JPEG_QUALITY, 90])
print("KONIEC_REFERENCJI")
