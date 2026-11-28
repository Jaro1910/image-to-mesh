"""RealESRGAN x4 bez zmiany proporcji: upscale.py <katalog_wyj> plik1.png ... – czasy: ładowanie modelu i każdy obraz."""
import sys as _sys_sc, pathlib as _pl_sc; _sys_sc.path.insert(0, str(_pl_sc.Path(__file__).resolve().parents[2])); from sciezki import sciezka, CODE as KOD_PROGRAMU  # noqa: E402,E401 – ścieżki: configs/sciezki.json (UI ⚙ Ścieżki)
import sys, time
from pathlib import Path
import numpy as np, torch
from PIL import Image
from spandrel import ModelLoader
t0 = time.monotonic()
model = ModelLoader().load_from_file(str(sciezka("wagi_esrgan", wymagana=True))).to("cuda").eval()
torch.cuda.synchronize(); print(f"ładowanie modelu: {time.monotonic()-t0:.1f} s", flush=True)
for p in sys.argv[2:]:
    t = time.monotonic()
    im = Image.open(p).convert("RGB")
    x = torch.from_numpy(np.asarray(im).astype(np.float32) / 255).permute(2, 0, 1).unsqueeze(0).cuda()
    with torch.no_grad():
        y = model(x).clamp(0, 1)
    torch.cuda.synchronize(); tg = time.monotonic() - t
    out = Image.fromarray((y[0].permute(1, 2, 0).cpu().numpy() * 255).round().astype(np.uint8))
    wy = Path(sys.argv[1]) / (Path(p).stem + "_4k.png"); out.save(wy)
    print(f"{Path(p).name} {im.size} -> {out.size}: GPU {tg:.1f} s, z zapisem {time.monotonic()-t:.1f} s, VRAM max {torch.cuda.max_memory_allocated()/2**30:.1f} GB", flush=True)
print(f"razem: {time.monotonic()-t0:.1f} s")
