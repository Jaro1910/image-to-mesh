"""Upscale x4 z odtwarzaniem szczegółów – SeedVR2 7B sharp (ComfyUI, węzły wbudowane). Zastępuje RealESRGAN (upscale.py), który tylko
powiększał i wygładzał (autor 3.11.2026). To samo wywołanie i te same nazwy wyników co upscale.py:

    upscale_seedvr2.py <katalog_wyj> plik1.png ...      -> <katalog_wyj>/<stem>_4k.png

Karta: CUDA_VISIBLE_DEVICES z otoczenia. ComfyUI startuje bez okna na wolnym porcie, z katalogami wejścia/wyjścia/użytkownika
w <katalog_wyj>/.seedvr2 (nic nie trafia do instalacji ComfyUI), po pracy jest zatrzymywane, a katalog usuwany.
Kolor po upscale dopasowywany do oryginału (SeedVR2PostProcessing, lab).
"""
import sys as _sys_sc, pathlib as _pl_sc; _sys_sc.path.insert(0, str(_pl_sc.Path(__file__).resolve().parents[1])); from sciezki import sciezka, CODE as KOD_PROGRAMU  # noqa: E402,E401 – ścieżki: configs/sciezki.json (UI ⚙ Ścieżki)
import json
import shutil
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

COMFY = sciezka("comfyui", wymagana=True)
UNET = "seedvr2_7b_sharp_int8_convrot.safetensors"
SKALA = 4.0
WYJ = Path(sys.argv[1]); PLIKI = [Path(p) for p in sys.argv[2:]]
T = WYJ / ".seedvr2"
t0 = time.monotonic()
shutil.rmtree(T, ignore_errors=True)
for d in ("in", "out", "user", "tmp"):
    (T / d).mkdir(parents=True)
with socket.socket() as s:
    s.bind(("127.0.0.1", 0)); PORT = s.getsockname()[1]
log = open(T / "comfy.log", "w")
proc = subprocess.Popen([str(COMFY / "venv/bin/python"), "main.py", "--listen", "127.0.0.1", "--port", str(PORT), "--disable-auto-launch",
                         "--input-directory", str(T / "in"), "--output-directory", str(T / "out"), "--user-directory", str(T / "user"),
                         "--temp-directory", str(T / "tmp")], cwd=COMFY, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)


def api(p, d=None):
    r = urllib.request.Request(f"http://127.0.0.1:{PORT}{p}", data=json.dumps(d).encode() if d else None, headers={"Content-Type": "application/json"})
    return json.loads(urllib.request.urlopen(r, timeout=30).read())


kod = 0
try:
    for _ in range(300):
        if proc.poll() is not None:
            raise RuntimeError("ComfyUI nie wystartowało: " + (T / "comfy.log").read_text(errors="replace")[-500:])
        try:
            api("/system_stats"); break
        except OSError:
            time.sleep(1)
    vae = next(v for v in api("/object_info/VAELoader")["VAELoader"]["input"]["required"]["vae_name"][0] if "seedvr2" in v)
    print(f"ComfyUI gotowe: {time.monotonic() - t0:.0f} s, model {UNET}, VAE {vae}", flush=True)
    for p in PLIKI:
        t = time.monotonic()
        shutil.copy2(p, T / "in" / p.name)
        g = {"1": {"class_type": "LoadImage", "inputs": {"image": p.name}},
             "2": {"class_type": "ResizeImageMaskNode", "inputs": {"input": ["1", 0], "resize_type": "scale by multiplier", "resize_type.multiplier": SKALA, "scale_method": "lanczos"}},
             "3": {"class_type": "SeedVR2Preprocess", "inputs": {"resized_images": ["2", 0]}},
             "4": {"class_type": "VAELoader", "inputs": {"vae_name": vae}},
             "5": {"class_type": "VAEEncodeTiled", "inputs": {"pixels": ["3", 0], "vae": ["4", 0], "tile_size": 512, "overlap": 128, "temporal_size": 64, "temporal_overlap": 8}},
             "6": {"class_type": "UNETLoader", "inputs": {"unet_name": UNET, "weight_dtype": "default"}},
             "7": {"class_type": "SeedVR2Conditioning", "inputs": {"model": ["6", 0], "vae_conditioning": ["5", 0]}},
             "8": {"class_type": "KSampler", "inputs": {"model": ["6", 0], "positive": ["7", 0], "negative": ["7", 1], "latent_image": ["5", 0], "seed": 42, "steps": 1,
                                                        "cfg": 1.0, "sampler_name": "euler", "scheduler": "simple", "denoise": 1.0}},
             "9": {"class_type": "VAEDecodeTiled", "inputs": {"samples": ["8", 0], "vae": ["4", 0], "tile_size": 512, "overlap": 128, "temporal_size": 64, "temporal_overlap": 8}},
             "10": {"class_type": "SeedVR2PostProcessing", "inputs": {"images": ["9", 0], "original_resized_images": ["2", 0], "color_correction_method": "lab"}},
             "11": {"class_type": "SaveImage", "inputs": {"images": ["10", 0], "filename_prefix": p.stem}}}
        pid = api("/prompt", {"prompt": g})["prompt_id"]
        while True:
            h = api(f"/history/{pid}")
            if pid in h:
                break
            if proc.poll() is not None:
                raise RuntimeError("ComfyUI padło: " + (T / "comfy.log").read_text(errors="replace")[-500:])
            time.sleep(1)
        st = h[pid].get("status", {})
        if st.get("status_str") != "success":
            raise RuntimeError(f"{p.name}: " + json.dumps([m for m in st.get("messages", []) if m[0] == "execution_error"])[:600])
        wy = WYJ / (p.stem + "_4k.png")
        shutil.move(str(sorted((T / "out").glob(p.stem + "_*.png"))[-1]), wy)
        from PIL import Image
        print(f"{p.name} -> {Image.open(wy).size}: {time.monotonic() - t:.1f} s", flush=True)
except Exception as e:  # noqa: BLE001
    print(f"BŁĄD upscale SeedVR2: {e}", flush=True); kod = 1
finally:
    proc.terminate()
    try:
        proc.wait(30)
    except subprocess.TimeoutExpired:
        proc.kill()
    log.close()
    if not kod:
        shutil.rmtree(T, ignore_errors=True)
print(f"razem: {time.monotonic() - t0:.1f} s")
sys.exit(kod)
