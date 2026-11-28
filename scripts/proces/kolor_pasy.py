"""Ręczna korekta koloru profili jednej postaci: dopasowanie Lab (średnia, odchylenie) profilu do przodu w 14 pasach wysokości sylwetki,
parametry wygładzone między pasami; opcjonalnie pasy w zakresie OD–DO (ułamek wysokości od góry, np. spódnica 0.36–0.93) dopasowane do TYŁU.
Oryginały w zaakceptowane/<ID>/ bez zmian; wynik <ID>_profil_<strona>_qwen_pasy.png w katalogu wyjścia.
    python kolor_pasy.py <ID> <katalog_wyjscia> [OD DO]"""
import sys as _sys_sc, pathlib as _pl_sc; _sys_sc.path.insert(0, str(_pl_sc.Path(__file__).resolve().parents[2])); from sciezki import sciezka, CODE as KOD_PROGRAMU  # noqa: E402,E401 – ścieżki: configs/sciezki.json (UI ⚙ Ścieżki)
import sys
import cv2
import numpy as np
from scipy.ndimage import gaussian_filter1d
ID, WY = sys.argv[1], sys.argv[2]; N = 14; OD, DO = (float(sys.argv[3]), float(sys.argv[4])) if len(sys.argv) > 4 else (2.0, 2.0)
import os
Z = os.environ.get("ZRODLO") or f"{os.environ.get('PIPELINE_OUT') or sciezka('output_domyslny', wymagana=True)}/zaakceptowane/{ID}"


def maska(o):
    return np.any(o < 232, axis=2)


def pasy(o, m):
    ys = np.where(m.any(1))[0]; y0, y1 = ys.min(), ys.max() + 1
    lab = cv2.cvtColor(o, cv2.COLOR_BGR2LAB).astype(np.float32)
    st = []
    for k in range(N):
        a, b = y0 + (y1 - y0) * k // N, y0 + (y1 - y0) * (k + 1) // N
        p = lab[a:b][m[a:b]]
        st.append((p.mean(0), p.std(0) + 1e-3) if len(p) > 50 else (None, None))
    return y0, y1, lab, st


p = cv2.imread(f"{Z}/{ID}_przod.png"); _, _, _, sp = pasy(p, maska(p))
if OD <= 1.0:
    t = cv2.imread(f"{Z}/{ID}_tyl.png"); _, _, _, st_ = pasy(t, maska(t))
    sp = [st_[k] if OD <= (k + 0.5) / N <= DO else sp[k] for k in range(N)]
for strona in ("lewy", "prawy"):
    q = cv2.imread(f"{Z}/{ID}_profil_{strona}_qwen.png"); m = maska(q)
    y0, y1, lab, sq = pasy(q, m)
    ok = [k for k in range(N) if sp[k][0] is not None and sq[k][0] is not None]
    sk = np.ones((N, 3)); pr = np.zeros((N, 3))
    for k in ok:
        sk[k] = np.clip(sp[k][1] / sq[k][1], 0.6, 1.6); pr[k] = sp[k][0] - sq[k][0] * sk[k]
    for k in range(N):
        if k not in ok:
            j = min(ok, key=lambda j: abs(j - k)); sk[k], pr[k] = sk[j], pr[j]
    sk = gaussian_filter1d(sk, 0.8, axis=0); pr = gaussian_filter1d(pr, 0.8, axis=0)
    yc = y0 + (np.arange(N) + 0.5) * (y1 - y0) / N; yy = np.arange(q.shape[0])
    S = np.stack([np.interp(yy, yc, sk[:, c]) for c in range(3)], 1)[:, None, :]
    P = np.stack([np.interp(yy, yc, pr[:, c]) for c in range(3)], 1)[:, None, :]
    nowy = np.clip(lab * S + P, 0, 255).astype(np.uint8)
    w = cv2.cvtColor(nowy, cv2.COLOR_LAB2BGR); w[~m] = q[~m]
    cv2.imwrite(f"{WY}/{ID}_profil_{strona}_qwen_pasy.png", w)
    print("@@", strona, "zapisany")
