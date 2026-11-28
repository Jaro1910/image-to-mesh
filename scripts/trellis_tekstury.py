"""Karta 5: teksturowanie potokiem TRELLIS.2 (MIT). Model ładowany raz na proces; zadania z pliku JSON:
    {"zadania": [{"id": "...", "czesc": "glowa", "mesh": "glowa.glb", "obraz": "glowa_przod.png", "wyjscie": "glowa_tex.glb",
                  "tex": 2048}, ...]}
Każde zadanie: bryła (GLB, dowolny układ) + obraz -> GLB z teksturą, w układzie i skali wejścia. Na stdout „@@ {json}”:
etap / gotowe (czas_s, trojkaty) / blad. Nic z sieci: DINOv3 i RMBG z lokalnych folderów (texturing_pipeline_lokalny.json).
Uruchamianie: envs/trellis2/bin/python trellis_tekstury.py zadania.json  (CUDA_VISIBLE_DEVICES wybiera kartę)."""
import sys as _sys_sc, pathlib as _pl_sc; _sys_sc.path.insert(0, str(_pl_sc.Path(__file__).resolve().parents[1])); from sciezki import sciezka, CODE as KOD_PROGRAMU  # noqa: E402,E401 – ścieżki: configs/sciezki.json (UI ⚙ Ścieżki)
import json
import os
import sys
import time

os.environ["PYTORCH_CUDA_ALLOC_CONF"] = "expandable_segments:True"
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"
sys.path.insert(0, str(sciezka("repo_trellis", wymagana=True)))
from pathlib import Path

import numpy as np
import torch
import trimesh
from PIL import Image

WAGI = str(sciezka("wagi_trellis", wymagana=True))
KONFIG = "texturing_pipeline_lokalny.json"


def wyslij(**d):
    print("@@ " + json.dumps(d, ensure_ascii=False), flush=True)


zadania = json.loads(Path(sys.argv[1]).read_text())["zadania"]
from trellis2.pipelines import Trellis2TexturingPipeline  # noqa: E402

t = time.monotonic()
wyslij(etap="ładowanie modelu tekstur TRELLIS")
pipeline = Trellis2TexturingPipeline.from_pretrained(WAGI, config_file=KONFIG)
pipeline.cuda()
wyslij(etap="model załadowany", czas_s=round(time.monotonic() - t, 1))
bledy = 0
for nr, z in enumerate(zadania, 1):
    t = time.monotonic()
    wyslij(etap="teksturowanie", id=z["id"], czesc=z.get("czesc", "caly"), element=nr, z=len(zadania))
    try:
        m = trimesh.load(z["mesh"], force="mesh", process=False)
        v = np.asarray(m.vertices)
        mn, mx = v.min(0), v.max(0)
        center, scale = (mn + mx) / 2, 0.99999 / (mx - mn).max()
        img = Image.open(z["obraz"]).convert("RGB")
        out = pipeline.run(m, img, seed=int(z.get("seed", 42)), resolution=1024, texture_size=int(z.get("tex", 2048)))
        out.vertices = np.asarray(out.vertices) / scale + center      # wynik jest w osiach wejścia – cofamy tylko skalę i środek
        out.export(z["wyjscie"])
        wyslij(gotowe=z["id"], czesc=z.get("czesc", "caly"), element=nr, z=len(zadania), czas_s=round(time.monotonic() - t, 1),
               trojkaty=int(out.faces.shape[0]), vram_gb=round(torch.cuda.max_memory_reserved() / 1024**3, 2))
    except Exception as e:  # noqa: BLE001 – jeden błąd nie zatrzymuje partii
        bledy += 1
        wyslij(blad=f"{type(e).__name__}: {e}", id=z["id"], czesc=z.get("czesc", "caly"), element=nr, z=len(zadania))
    torch.cuda.empty_cache()
sys.exit(1 if bledy == len(zadania) and zadania else 0)
