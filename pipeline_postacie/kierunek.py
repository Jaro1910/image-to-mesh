"""Kierunek wygenerowanych profili przed teksturą: porównanie z renderem bryły, lustro gdy pasuje lepiej. Surowy plik bez zmian, wynik <widok>_qwen_ok.png.
Pokrycie sylwetki < 0,6: profil odrzucony, bez _ok. Mała różnica: oznaczenie „watpliwe”, grafika bez zmian.

    envs/trellis2/bin/python pipeline_postacie/kierunek.py ID ...       Na stdout: „@@ {json}”.
"""
import sys as _sys_sc, pathlib as _pl_sc; _sys_sc.path.insert(0, str(_pl_sc.Path(__file__).resolve().parents[1])); from sciezki import sciezka, CODE as KOD_PROGRAMU  # noqa: E402,E401 – ścieżki: configs/sciezki.json (UI ⚙ Ścieżki)
import json
import sys
from pathlib import Path

import cv2
import numpy as np

KAT = Path(__import__("os").environ.get("PIPELINE_OUT") or str(sciezka("output_domyslny", wymagana=True))) / "05_tekstury/4widoki"
maska = lambda o: np.any(o < 235, axis=2)


def iou(a, b):
    ma, mb = maska(a), maska(b)
    return float((ma & mb).sum() / max((ma | mb).sum(), 1))


for ID in sys.argv[1:]:
    Q = KAT / ID.lower().replace("-", "_") / "qwen_boki"; R = {"id": ID}
    for v in ("profil_lewy", "profil_prawy"):
        g = cv2.imread(str(Q / f"{v}_qwen.png"), cv2.IMREAD_COLOR); r = cv2.imread(str(Q / f"render_{v}.png"), cv2.IMREAD_COLOR); o = cv2.flip(g, 1)
        t, n = iou(g, r), iou(o, r)
        if max(t, n) < 0.6:
            (Q / f"{v}_qwen_ok.png").unlink(missing_ok=True); R[v] = {"odrzucony": round(max(t, n), 3)}; continue
        zm = n > t + 0.02
        cv2.imwrite(str(Q / f"{v}_qwen_ok.png"), o if zm else g); R[v] = {"iou": round(max(t, n), 3), "lustro": zm, "watpliwe": abs(t - n) < 0.02}
    print("@@", json.dumps(R, ensure_ascii=False), flush=True)
