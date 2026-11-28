"""Dopasowanie widoków do obrysu bryły (autor 1.11.2026). Góra: zawsze dociągnięcie (dociagnij_do_bryly.py), jedna gładka deformacja całego obrazu.
Profile: najpierw samo ustawienie całego obrazu w kadrze (rejestruj_widok.py); dociągnięcie tylko, gdy pokrycie sylwetki < PROG_PROFIL.
Przód i tył NIE są rozciągane (z nich powstała bryła), dół pominięty. Orientacja grafik musi być już poprawna.
Wejście: <stem>_kolor.png (po korekcie koloru) albo <stem>_4k.png (KOLOR=0 – oryginał). Wynik: <widok>_rej.png (+_odl),
grafiki_po_dopasowaniu.png, dopasowanie_bokow.json.

    KOLOR=1|0 dopasuj_boki.py <katalog_postaci> <ID>
"""
import json
import os
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np

K = Path(sys.argv[1]); ID = sys.argv[2]; TU = Path(__file__).resolve().parent
KOLOR = os.environ.get("KOLOR", "1") == "1"
WIDOKI = ["profil_lewy", "profil_prawy"]
PROG_PROFIL = 0.95
DOCIAGNIJ = os.environ.get("DOCIAGNIJ", "auto")   # auto: tylko gdy pokrycie < PROG_PROFIL | zawsze | nigdy (samo ustawienie w kadrze) – wybór w programie
R = {"id": ID, "zrodlo_koloru": "po korekcie (_kolor.png)" if KOLOR else "oryginał (_4k.png)", "widoki": {}}
wiersze = []
for v in WIDOKI:
    we = K / (f"{v}_qwen_kolor.png" if KOLOR else f"{v}_qwen_4k.png"); pod = K / f"podglad_{v}.jpg"
    wynik = None
    if v != "gora":
        wyp = K / f"{we.stem}_wyp.png"
        subprocess.run([sys.executable, "-I", str(TU / "wypelnij.py"), str(we), str(wyp)], capture_output=True, text=True)
        r = subprocess.run([sys.executable, "-I", str(TU / "rejestruj_widok.py"), str(K / f"wzorzec_{v}.png"), str(we), str(wyp), str(K / f"{v}_rej.png"), str(pod), "--bez_glowy"], capture_output=True, text=True)
        l = next((x for x in r.stdout.splitlines() if x.startswith("@@")), None)
        if l and (DOCIAGNIJ == "nigdy" or (DOCIAGNIJ == "auto" and json.loads(l[3:])["iou"] >= PROG_PROFIL)):
            wynik = {"iou": json.loads(l[3:])["iou"], "metoda": "ustawienie w kadrze, bez rozciągania" + (" (dociągnięcie wyłączone)" if DOCIAGNIJ == "nigdy" else "")}
    if wynik is None:
        r = subprocess.run([sys.executable, "-I", str(TU / "dociagnij_do_bryly.py"), str(K / f"wzorzec_{v}.png"), str(we), str(K / f"{v}_rej.png"), str(pod)], capture_output=True, text=True)
        l = next((x for x in r.stdout.splitlines() if x.startswith("@@")), None)
        if not l:
            print("@@", json.dumps({"id": ID, "blad": v, "stderr": r.stderr[-400:]}, ensure_ascii=False)); sys.exit(1)
        wynik = {**json.loads(l[3:]), "metoda": "dociągnięcie"}
    R["widoki"][v] = {"zrodlo": we.name, **wynik}
    a = cv2.imread(str(pod)); a = cv2.resize(a, (2400, int(a.shape[0] * 2400 / a.shape[1]))); cv2.putText(a, f"{ID} {v} IoU {R['widoki'][v]['iou']} {R['widoki'][v]['metoda']}", (10, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 255), 2); wiersze.append(a)
cv2.imwrite(str(K / "grafiki_po_dopasowaniu.png"), np.vstack(wiersze))
(K / "dopasowanie_bokow.json").write_text(json.dumps(R, ensure_ascii=False, indent=1))
print("@@", json.dumps({"id": ID, **{v: i["iou"] for v, i in R["widoki"].items()}}, ensure_ascii=False))
