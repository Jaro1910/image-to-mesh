"""Wycinanie tła z grafik 2D (karta „Tło 2D”, autor 27.11.2026): BiRefNet (MIT; autor 27.11: wycina lepiej niż RMBG-2.0, mniej białej otoczki) -> przezroczysty PNG (kolor z oryginału, alfa z maski),
ten sam sposób zapisu co surowce 2D rundy 2 (25.11.2026, tam jeszcze RMBG-2.0). Oryginały bez zmian; kopie w podfolderze „bez tla” wybranego folderu.

    envs/trellis2/bin/python scripts/proces/usun_tlo.py <folder> [--nadpisz]
Bierze pliki png / jpg / jpeg / webp z folderu (bez podfolderów). Wynik: <folder>/bez tla/<nazwa>.png; gotowe pomijane (chyba że --nadpisz).
Ostatnia linia: KONIEC_TLA.
"""
import sys as _sys_sc, pathlib as _pl_sc; _sys_sc.path.insert(0, str(_pl_sc.Path(__file__).resolve().parents[2])); from sciezki import sciezka, CODE as KOD_PROGRAMU  # noqa: E402,E401 – ścieżki: configs/sciezki.json (UI ⚙ Ścieżki)
import sys
import time
from pathlib import Path

import torch
from PIL import Image
from torchvision import transforms
from transformers import AutoModelForImageSegmentation

MODEL = str(sciezka("wagi_tlo", wymagana=True))
F = Path(sys.argv[1]); NADPISZ = "--nadpisz" in sys.argv
W = F / "bez tla"; W.mkdir(exist_ok=True)
pliki = sorted(p for p in F.iterdir() if p.is_file() and p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp"))
do_zrobienia = [p for p in pliki if NADPISZ or not (W / f"{p.stem}.png").exists()]
print(f"{time.strftime('%H:%M:%S')} folder: {F} – obrazów {len(pliki)}, do zrobienia {len(do_zrobienia)} (gotowe pomijane: {len(pliki) - len(do_zrobienia)})", flush=True)
if do_zrobienia:
    t0 = time.monotonic()
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    m = AutoModelForImageSegmentation.from_pretrained(MODEL, trust_remote_code=True).to(dev).eval()
    if dev == "cuda":
        m = m.half()
    tr = transforms.Compose([transforms.Resize((1024, 1024)), transforms.ToTensor(), transforms.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225])])
    print(f"{time.strftime('%H:%M:%S')} model {Path(MODEL).name} wczytany ({dev}) w {time.monotonic() - t0:.1f} s", flush=True)
    for n, p in enumerate(do_zrobienia, 1):
        t = time.monotonic()
        try:
            im = Image.open(p).convert("RGB"); x = tr(im).unsqueeze(0).to(dev)
            with torch.no_grad():
                maska = m(x.half() if dev == "cuda" else x)[-1].sigmoid().float().cpu()[0, 0]
            im.putalpha(transforms.ToPILImage()(maska).resize(im.size, Image.BILINEAR))
            im.save(W / f"{p.stem}.png")
            print(f"{time.strftime('%H:%M:%S')} [{n}/{len(do_zrobienia)}] {p.name} -> bez tla/{p.stem}.png ({im.size[0]}×{im.size[1]}, {time.monotonic() - t:.1f} s)", flush=True)
        except Exception as e:  # noqa: BLE001
            print(f"{time.strftime('%H:%M:%S')} [{n}/{len(do_zrobienia)}] BŁĄD {p.name}: {e}", flush=True)
print("KONIEC_TLA", flush=True)
