"""Maska zasięgu przodu przy twarzy: w <widok>_rej_odl.png przodu zeruje pas poza owalem twarzy (od poziomu oczu do brody), żeby włosy i cień ze zdjęcia nie trafiały na policzek bryły.
Tam zostaje warstwa niższa. Owal z punktów konturu MediaPipe; obraz przodu nie jest zmieniany.

    envs/trellis2/bin/python pipeline_postacie/maska_twarzy.py <katalog_postaci> [--pas 120]
"""
import sys as _sys_sc, pathlib as _pl_sc; _sys_sc.path.insert(0, str(_pl_sc.Path(__file__).resolve().parents[1])); from sciezki import sciezka, CODE as KOD_PROGRAMU  # noqa: E402,E401 – ścieżki: configs/sciezki.json (UI ⚙ Ścieżki)
import json
import sys
from pathlib import Path

import cv2
import mediapipe as mp
import numpy as np
from mediapipe.tasks.python import BaseOptions, vision

K = Path(sys.argv[1]); PAS = int(sys.argv[sys.argv.index("--pas") + 1]) if "--pas" in sys.argv else 120
MODEL = str(sciezka("wagi_mediapipe_twarz", wymagana=True))
OWAL = [10, 338, 297, 332, 284, 251, 389, 356, 454, 323, 361, 288, 397, 365, 379, 378, 400, 377, 152, 148, 176, 149, 150, 136, 172, 58, 132, 93, 234, 127, 162, 21, 54, 103, 67, 109]
r = cv2.imread(str(K / "przod_rej.png")); odl = cv2.imread(str(K / "przod_rej_odl.png")); nos = json.loads((K / "nos_przod.json").read_text())
u, v = int(nos["u"]), int(nos["v"]); x0, x1, y0, y1 = max(u - 500, 0), u + 500, max(v - 500, 0), v + 500
kr = r[y0:y1, x0:x1]; q = kr.shape[0] / 1024; sm = cv2.resize(kr, (int(kr.shape[1] / q), 1024), interpolation=cv2.INTER_AREA)
with vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(base_options=BaseOptions(model_asset_path=MODEL), num_faces=1, min_face_detection_confidence=0.2)) as det:
    wyn = det.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(sm, cv2.COLOR_BGR2RGB)))
if not wyn.face_landmarks:
    print("@@", json.dumps({"blad": "brak twarzy", "katalog": K.name})); sys.exit(0)
lm = wyn.face_landmarks[0]; pkt = lambda i: (x0 + lm[i].x * sm.shape[1] * q, y0 + lm[i].y * sm.shape[0] * q)
p = np.array([pkt(i) for i in OWAL], np.int32); m = np.zeros(r.shape[:2], np.uint8); cv2.fillPoly(m, [p], 255)
oczy_y = int((pkt(33)[1] + pkt(263)[1]) / 2); broda_y = int(pkt(152)[1])
s = 2 * PAS + 1; d = cv2.dilate(m, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (s, s)))
pas = (d > 0) & (m == 0); pas[:oczy_y] = False; pas[broda_y:] = False
odl[pas] = 0; cv2.imwrite(str(K / "przod_rej_odl.png"), odl)
kon = r.copy(); kon[pas] = (0.4 * kon[pas] + np.array([0, 0, 150])).astype(np.uint8); cv2.polylines(kon, [p], True, (0, 255, 0), 3)
cv2.imwrite(str(K / "maska_kontrola.jpg"), kon[y0:y1, x0:x1])
print("@@", json.dumps({"katalog": K.name, "owal_szer": int(np.ptp(p[:, 0])), "pas_px": int(pas.sum()), "oczy_y": oczy_y, "broda_y": broda_y}))
