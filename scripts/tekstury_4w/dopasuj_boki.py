"""Krok 2 metody autora (1.11.2026): profile, góra i dół wpasowane (skala, przesunięcie, wiersze) i rozciągnięte do sylwetki
bryły – deformacja CAŁEGO obrazu (rozciagnij_widok.py bez blokady głowy). Przód i tył NIE są rozciągane (z nich powstała bryła).
Wejście: <stem>_kolor.png (po korekcie koloru) albo <stem>_4k.png (KOLOR=0 – oryginał). Wynik: <widok>_rej.png (+_odl),
grafiki_po_dopasowaniu.png (wzorzec bryły | po wpasowaniu | po rozciągnięciu | nałożenie na bryłę), dopasowanie_bokow.json.

    KOLOR=1|0 dopasuj_boki.py <katalog_postaci> <ID>
"""
import sys as _sys_sc, pathlib as _pl_sc; _sys_sc.path.insert(0, str(_pl_sc.Path(__file__).resolve().parents[2])); from sciezki import sciezka, CODE as KOD_PROGRAMU  # noqa: E402,E401 – ścieżki: configs/sciezki.json (UI ⚙ Ścieżki)
import json
import os
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np

K = Path(sys.argv[1]); ID = sys.argv[2]; TU = Path(__file__).resolve().parent
PY = sys.executable; COMFY = str(sciezka("python_comfyui", wymagana=True))
KOLOR = os.environ.get("KOLOR", "1") == "1"
WIDOKI = ["profil_lewy", "profil_prawy", "gora", "dol"]
dop = json.loads((K / "dopasowanie.json").read_text()) if (K / "dopasowanie.json").exists() else {"widoki": {}}


def zrodlo(v):
    z = dop["widoki"].get(v, {}).get("zrodlo")
    return Path(z).stem if z else f"{v}_qwen"


def run(cmd):
    r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True)
    l = next((x for x in r.stdout.splitlines() if x.startswith("@@")), None)
    return (json.loads(l[3:]) if l else None), r.stderr[-300:]


R = {"id": ID, "zrodlo_koloru": "po korekcie (_kolor.png)" if KOLOR else "oryginał (_4k.png)", "widoki": {}}
H = 1000
def kafel(img, tekst):
    im = cv2.resize(img, (int(img.shape[1] * H / img.shape[0]), H), interpolation=cv2.INTER_AREA)
    cv2.putText(im, tekst, (12, 40), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (0, 0, 255), 3); return im
wiersze = []
for v in WIDOKI:
    stem = zrodlo(v); we = K / (f"{stem}_kolor.png" if KOLOR else f"{stem}_4k.png"); wyp = K / f"{stem}_{'kolor' if KOLOR else '4k'}_wyp.png"
    if not wyp.exists():
        subprocess.run([COMFY, "-I", TU / "wypelnij.py", we, wyp], capture_output=True)
    rej = K / f"{v}_rej.png"
    w, e = run([PY, "-I", TU / "rozciagnij_do_obrysu.py", K / f"wzorzec_{v}.png", we, wyp, rej, *(["--obrot_auto"] if v in ("gora", "dol") else ["--profil"])])
    if not w:
        R["widoki"][v] = {"zrodlo": we.name, "blad": e}; print("BLAD", v, e); continue
    R["widoki"][v] = {"zrodlo": we.name, **w}
    wz = cv2.imread(str(K / f"wzorzec_{v}.png"), cv2.IMREAD_UNCHANGED); mr = wz[..., 3] > 128; wzb = wz[..., :3].copy(); wzb[~mr] = 255
    b = cv2.imread(str(rej)); odl = cv2.imread(str(rej).replace(".png", "_odl.png"), cv2.IMREAD_GRAYSCALE); bb = b.copy(); bb[odl == 0] = 255
    nak = cv2.addWeighted(wzb, 0.5, bb, 0.5, 0); kont, _ = cv2.findContours(mr.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE); cv2.drawContours(nak, kont, -1, (0, 0, 255), 4)
    zr = cv2.imread(str(rej).replace(".png", "_zrodlo.png")); s_ = max(zr.shape[:2]); zb = np.full((s_, s_, 3), 255, np.uint8); y_, x_ = (s_ - zr.shape[0]) // 2, (s_ - zr.shape[1]) // 2; zb[y_:y_ + zr.shape[0], x_:x_ + zr.shape[1]] = zr
    wiersze.append(np.hstack([kafel(wzb, f"{ID} {v}: BRYLA"), kafel(zb, f"grafika, obrot {w['obrot']}"), kafel(bb, f"po rozciagnieciu IoU {w['iou']} max {w.get('rozciagniecie_max_px')} px"), kafel(nak, "nalozenie, obrys bryly")]))
W = max(r.shape[1] for r in wiersze)
cv2.imwrite(str(K / "grafiki_po_dopasowaniu.png"), np.vstack([np.pad(r, ((0, 0), (0, W - r.shape[1]), (0, 0)), constant_values=255) for r in wiersze]))
(K / "dopasowanie_bokow.json").write_text(json.dumps(R, ensure_ascii=False, indent=1))
print("@@", json.dumps({"id": ID, **{v: {k: i.get(k) for k in ("obrot", "iou_przed", "iou", "rozciagniecie_max_px", "zawiniecia_proc", "porownanie_obrotow")} for v, i in R["widoki"].items()}}, ensure_ascii=False))
