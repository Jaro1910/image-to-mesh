"""Dłonie na widokach postaci – MediaPipe Hand Landmarker (tools/mediapipe/hand_landmarker.task, model float16 ~8 MB, 27.11.2026).
Dla próbki koloru skóry (test koloru 2, scripts/runda2/testy_koloru/kolor_probki.py). Górna połowa sylwetki wycięta i powiększona x2/x3/x4 (na profilu dłoń ma ok. 40 px),
przód także w całości; zostają wykrycia z najwyższą pewnością, maks. 2 dłonie, bez powtórzeń tej samej dłoni.

    envs/mediapipe/bin/python scripts/proces/dlonie_mediapipe.py <wynik.json> <obraz.png> ...
Wynik: {obraz: [{"pewnosc": 0.97, "dlon": [[x, y], ...]}]} – punkty wnętrza dłoni (nadgarstek i nasady palców: 0, 1, 5, 9, 13, 17)
w pikselach obrazu źródłowego; [] = nie wykryto.
"""
import sys as _sys_sc, pathlib as _pl_sc; _sys_sc.path.insert(0, str(_pl_sc.Path(__file__).resolve().parents[2])); from sciezki import sciezka  # noqa: E402,E401 – ścieżki: configs/sciezki.json (UI ⚙ Ścieżki)
import json
import sys
from pathlib import Path

import cv2
import mediapipe as mp
import numpy as np
from mediapipe.tasks.python import BaseOptions, vision

MODEL = sciezka("wagi_mediapipe_dlonie", wymagana=True)
DLON = (0, 1, 5, 9, 13, 17)
opt = vision.HandLandmarkerOptions(base_options=BaseOptions(model_asset_path=str(MODEL)), num_hands=2,
                                   min_hand_detection_confidence=0.1, min_hand_presence_confidence=0.1)
wynik = {}
with vision.HandLandmarker.create_from_options(opt) as det:
    for p in sys.argv[2:]:
        im = cv2.imread(p, cv2.IMREAD_COLOR)
        m = np.any(im < 235, axis=2); ys, xs = np.nonzero(m); y0, y1 = ys.min(), ys.max(); h = y1 - y0
        kadry = [(0, 0, im.shape[1], im.shape[0], 1.0)]
        cy0, cy1 = max(0, int(y0 + 0.05 * h)), int(y0 + 0.5 * h); cx0, cx1 = max(0, xs.min() - 40), min(im.shape[1], xs.max() + 40)
        kadry += [(cx0, cy0, cx1, cy1, s) for s in (2.0, 3.0, 4.0)]
        znal = []
        for x0, y0_, x1, y1_, s in kadry:
            c = im[y0_:y1_, x0:x1]
            if s != 1.0:
                c = cv2.resize(c, None, fx=s, fy=s, interpolation=cv2.INTER_CUBIC)
            r = det.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(cv2.cvtColor(c, cv2.COLOR_BGR2RGB))))
            for lm, hd in zip(r.hand_landmarks, r.handedness):
                pk = [[x0 + lm[i].x * c.shape[1] / s, y0_ + lm[i].y * c.shape[0] / s] for i in DLON]
                znal.append({"pewnosc": round(hd[0].score, 3), "dlon": [[round(a, 1), round(b, 1)] for a, b in pk]})
        znal.sort(key=lambda d: -d["pewnosc"]); wyb = []
        for d in znal:                                      # ta sama dłoń z innego powiększenia – pomijana
            c = np.mean(d["dlon"], 0)
            if all(np.linalg.norm(c - np.mean(w["dlon"], 0)) > 0.03 * h for w in wyb):
                wyb.append(d)
            if len(wyb) == 2:
                break
        wynik[p] = wyb
        print(f"{Path(p).name}: {len(wyb)} dłoni {[w['pewnosc'] for w in wyb]}", flush=True)
Path(sys.argv[1]).write_text(json.dumps(wynik, indent=1))
print("KONIEC_DLONI", flush=True)
