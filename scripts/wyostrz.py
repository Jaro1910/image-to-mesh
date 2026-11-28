"""Karta 5: powiększenie wycinków referencji przez RealESRGAN x4 (spandrel z ComfyUI, wagi ze StabilityMatrix; BSD/MIT).
    <python_comfyui> wyostrz.py <rozmiar_wyjscia> plik1.png [plik2.png ...]
Każdy plik powiększony x4 modelem, potem Lanczos do rozmiar×rozmiar; plik nadpisany. Karta: CUDA_VISIBLE_DEVICES."""
import sys as _sys_sc, pathlib as _pl_sc; _sys_sc.path.insert(0, str(_pl_sc.Path(__file__).resolve().parents[1])); from sciezki import sciezka, CODE as KOD_PROGRAMU  # noqa: E402,E401 – ścieżki: configs/sciezki.json (UI ⚙ Ścieżki)
import json
import sys
import time

import numpy as np
import torch
from PIL import Image
from spandrel import ModelLoader

WAGI = str(sciezka("wagi_esrgan", wymagana=True))
rozmiar, pliki = int(sys.argv[1]), sys.argv[2:]
t = time.monotonic()
dev = "cuda" if torch.cuda.is_available() else "cpu"
model = ModelLoader().load_from_file(WAGI).to(dev).eval()
for p in pliki:
    im = Image.open(p).convert("RGB")
    if max(im.size) > 1024:                         # po x4 byłoby > 4096 – skalujemy w dół przed modelem
        im.thumbnail((1024, 1024), Image.LANCZOS)
    x = torch.from_numpy(np.asarray(im).astype(np.float32) / 255).permute(2, 0, 1).unsqueeze(0).to(dev)
    with torch.no_grad():
        y = model(x).clamp(0, 1)
    out = Image.fromarray((y[0].permute(1, 2, 0).cpu().numpy() * 255).round().astype(np.uint8))
    out.resize((rozmiar, rozmiar), Image.LANCZOS).save(p)
print("@@ " + json.dumps({"wyostrzone": len(pliki), "czas_s": round(time.monotonic() - t, 1), "model": "RealESRGAN_x4plus"}), flush=True)
