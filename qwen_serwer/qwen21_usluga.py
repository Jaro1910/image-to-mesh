#!/usr/bin/env python3
"""Usługa Qwen-Image 2.1 dla programu Image-to-Mesh (karty 1 i 4) – serwer HTTP (FastAPI) na localhost.

Rozwinięcie `ubuntu/ubnt_qwen_service.py` o trzy rzeczy, z których korzysta program:
1. `/generate` przyjmuje `images` – do 10 ścieżek obrazów referencyjnych (Qwen edit; prompt odwołuje się do nich jako
   „image 1”…„image N”).
2. `/generate` przyjmuje `out_dir` – folder zapisu wybrany w programie.
3. `GET /progress` – który krok dyfuzji właśnie się liczy (pasek postępu w UI).

Program uruchamia ją sam (ścieżka „qwen_usluga” w ⚙ Ścieżki) interpreterem z `<wagi_qwen>/venv-linux` i zatrzymuje po
bezczynności. Konfiguracja zmiennymi środowiska: QWEN_MODEL_DIR, QWEN_OUT_DIR, QWEN_HOST, QWEN_PORT, QWEN_IDLE_MIN.
"""

import gc
import inspect
import os
import random
import socket
import sys
import threading
import time
from contextlib import asynccontextmanager

HOST = os.environ.get("QWEN_HOST", "127.0.0.1")
PORT = int(os.environ.get("QWEN_PORT", "8010"))
BIND_WAIT_S = 20   # ile sekund czekać na zwolnienie portu (np. gdy poprzednia instancja się zamyka)

MIN_SIDE, MAX_SIDE = 512, 1792     # dozwolony zakres dla każdego boku
SIDE_MULTIPLE = 32                 # pipeline wymaga podzielności przez 32
MAX_IMAGES = 10                    # karta Qwen-Image 2.1: „up to 10 reference images”
DEFAULT_STEPS = 20       # user (S-035): „w wersji 2.0 przy 20 były te same efekty co przy 25 czy 30”
DEFAULT_TRUE_CFG = 4.0
# Własny cache Qwen-Image 2.1 (prefix KV): klucze i wartości tekstu i referencji nie zależą od
# kroku, więc liczy je pierwszy krok, a kolejne liczą tylko tokeny obrazu — ten sam wynik,
# mniej pracy w teorii. Żywy test 2026-10-21: krok tak samo długi (2,21 vs 2,20 s), a jakość
# gorsza — dlatego domyślnie WYŁĄCZONY, jak w oryginale; przełącznik `uslugi.qwen21.kv_cache`.
USE_KV_CACHE = os.environ.get("QWEN_KV_CACHE", "0") == "1"


def _bind_port():
    """Zajmuje port. Zwraca gniazdo albo None, jeśli port jest zajęty dłużej niż BIND_WAIT_S."""
    deadline = time.time() + BIND_WAIT_S
    while True:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            s.bind((HOST, PORT))
            return s
        except OSError:
            s.close()
            if time.time() > deadline:
                return None
            time.sleep(1)


# Port zajmujemy OD RAZU, przed importem torcha i ładowaniem wag — jak w oryginale.
_sock = None
if __name__ == "__main__":
    _sock = _bind_port()
    if _sock is None:
        print(f"Port {PORT} zajęty — usługa już działa lub się ładuje. Kończę.", flush=True)
        sys.exit(0)
    _sock.listen(2048)

import torch  # noqa: E402  (importy po zajęciu portu — celowo)
import uvicorn  # noqa: E402
from diffusers import QwenImage21Pipeline  # noqa: E402
from fastapi import FastAPI, HTTPException  # noqa: E402
from PIL import Image  # noqa: E402
from pydantic import BaseModel, Field, field_validator  # noqa: E402

MODEL_DIR = os.environ.get("QWEN_MODEL_DIR", os.path.dirname(os.path.abspath(sys.argv[0])))
OUT_DIR = os.path.expanduser(os.environ.get("QWEN_OUT_DIR", "~/qwen_output"))
IDLE_TIMEOUT_MIN = float(os.environ.get("QWEN_IDLE_MIN", "10"))

# Rozmieszczenie komponentów jak w oryginale: text_encoder → cuda:1, transformer + VAE → cuda:0.
MAX_MEMORY = {0: "18GB", 1: "22GB"}
# Tryb „jedna karta” (S-035, test usera: Strata zostaje na 3090, obraz liczy się na 3080):
# model czeka w RAM, na kartę wchodzi tylko ten komponent, który akurat liczy
# (enkoder → transformer → VAE). Kartę wybiera program przez CUDA_VISIBLE_DEVICES.
TRYB = os.environ.get("QWEN_TRYB", "dwie_karty")
# Dłuższy bok powyżej tej wartości → VAE dekoduje kaflami (mniej pamięci).
VAE_TILING_ABOVE = 1024
VAE_TILE = dict(tile_sample_min_height=512, tile_sample_min_width=512,
                tile_sample_stride_height=384, tile_sample_stride_width=384)

state = {}
gpu_lock = threading.Lock()   # jedno zadanie naraz na GPU
# `phase`: prompt (enkoder tekstu, przed 1. krokiem) → kroki → dekodowanie (VAE po
# ostatnim kroku) — z tego UI pokazuje osobno każdy etap.
progress = {"active": False, "step": 0, "total": 0, "started": None, "cancel": False, "phase": ""}


def idle_watcher(server):
    limit = IDLE_TIMEOUT_MIN * 60
    interval = max(1.0, min(15.0, limit / 4))
    while not server.should_exit:
        time.sleep(interval)
        if gpu_lock.locked():
            continue
        if time.monotonic() - state.get("last_activity", time.monotonic()) > limit:
            print(f"Bezczynność > {IDLE_TIMEOUT_MIN} min — zamykam usługę i zwalniam GPU.", flush=True)
            server.should_exit = True


@asynccontextmanager
async def lifespan(app):
    os.makedirs(OUT_DIR, exist_ok=True)
    print(f"Ładowanie modelu Qwen-Image-2.1 z {MODEL_DIR}...", flush=True)
    if TRYB == "offload":
        pipe = QwenImage21Pipeline.from_pretrained(MODEL_DIR, torch_dtype=torch.bfloat16)
        pipe.enable_model_cpu_offload(gpu_id=0)
        print("Tryb jednej karty: komponenty w RAM, na GPU po kolei (model CPU offload)", flush=True)
    else:
        pipe = QwenImage21Pipeline.from_pretrained(
            MODEL_DIR, torch_dtype=torch.bfloat16, device_map="balanced", max_memory=MAX_MEMORY)
        print("Rozkład komponentów na GPU:", pipe.hf_device_map, flush=True)
    call_params = set(inspect.signature(pipe.__call__).parameters)
    state["images"] = "image" in call_params
    state["step_cb"] = "callback_on_step_end" in call_params
    state["pipe"] = pipe
    state["last_activity"] = time.monotonic()
    if IDLE_TIMEOUT_MIN > 0 and "server" in state:
        threading.Thread(target=idle_watcher, args=(state["server"],), daemon=True).start()
    print(f"Usługa gotowa: http://{HOST}:{PORT}", flush=True)
    yield
    state.clear()


app = FastAPI(title="Qwen-Image-2.1 (Image-to-Mesh)", lifespan=lifespan)


def check_side(v):
    if v is None:
        return None
    if v < MIN_SIDE or v > MAX_SIDE:
        raise ValueError(f"musi być w zakresie {MIN_SIDE}-{MAX_SIDE}")
    if v % SIDE_MULTIPLE:
        raise ValueError(f"musi być podzielne przez {SIDE_MULTIPLE}")
    return v


def fit_size(w, h):
    """Rozmiar wyjścia z proporcji pierwszej referencji: dłuższy bok najwyżej 1024."""
    scale = min(1.0, 1024 / max(w, h))

    def snap(v):
        v = int(round(v / SIDE_MULTIPLE)) * SIDE_MULTIPLE
        return max(MIN_SIDE, min(MAX_SIDE, v))
    return snap(w * scale), snap(h * scale)


def resolve_out_dir(out_dir):
    """Folder zapisu: bezwzględny albo domyślny. Tworzymy go, bo user mógł wpisać nowy."""
    folder = os.path.expanduser(out_dir) if out_dir else OUT_DIR
    if not os.path.isabs(folder):
        raise HTTPException(status_code=422, detail=f"out_dir musi być ścieżką bezwzględną: {out_dir}")
    try:
        os.makedirs(folder, exist_ok=True)
    except OSError as e:
        raise HTTPException(status_code=422, detail=f"nie mogę utworzyć folderu {folder}: {e}")
    return folder


def load_images(paths):
    """Referencje z dysku (usługa działa na tym samym komputerze co program)."""
    images = []
    for path in paths:
        if not os.path.isfile(path):
            raise HTTPException(status_code=404, detail=f"brak pliku referencji: {path}")
        try:
            img = Image.open(path)
            img.load()
        except OSError as e:
            raise HTTPException(status_code=422, detail=f"nie da się otworzyć {path}: {e}")
        # RGBA zostaje — pipeline sam spłaszcza kopię dla enkodera, a VAE czyta alfę.
        images.append(img if img.mode in ("RGB", "RGBA") else img.convert("RGB"))
    return images


class GenerateRequest(BaseModel):
    prompt: str = Field(min_length=1)
    negative_prompt: str = " "            # pusty string nie włącza true CFG, więc zamieniamy na " "
    width: int | None = None              # brak = 1024, a z referencjami z proporcji pierwszej
    height: int | None = None
    steps: int = Field(DEFAULT_STEPS, ge=1, le=100)
    true_cfg_scale: float = Field(DEFAULT_TRUE_CFG, ge=1.0, le=20.0)
    seed: int | None = Field(None, ge=0, le=2**32 - 1)
    images: list[str] = Field(default_factory=list, max_length=MAX_IMAGES)
    out_dir: str | None = None

    @field_validator("width", "height")
    @classmethod
    def _side(cls, v):
        return check_side(v)


def step_callback(total):
    """Callback na koniec kroku: licznik dla `/progress` i linia w logu."""
    t_start = time.time()

    def on_step_end(pipe, step, timestep, callback_kwargs):
        if progress["cancel"]:
            pipe._interrupt = True       # pipeline kończy pętlę dyfuzji po tym kroku
        done = step + 1
        progress["step"] = done
        progress["phase"] = "dekodowanie" if done >= total else "kroki"
        per_step = (time.time() - t_start) / done
        print(f"[generate] krok {done}/{total} (zostało ~{per_step * (total - done):.0f} s)", flush=True)
        return callback_kwargs

    return {"callback_on_step_end": on_step_end} if state.get("step_cb") else {}


def free_gpu_memory():
    gc.collect()
    for i in range(torch.cuda.device_count()):
        with torch.cuda.device(i):
            torch.cuda.empty_cache()


@app.get("/health")
def health():
    ready = "pipe" in state
    return {
        "status": "ok" if ready else "loading",
        "device_map": getattr(state["pipe"], "hf_device_map", None) if ready else None, "tryb": TRYB,
        "min_side": MIN_SIDE, "max_side": MAX_SIDE, "side_multiple": SIDE_MULTIPLE,
        "max_images": MAX_IMAGES if state.get("images", True) else 0,
        "progress": True, "cancel": True, "out_dir": OUT_DIR,
    }


@app.get("/progress")
def get_progress():
    return dict(progress)


@app.post("/cancel")
def cancel():
    """Stop z programu: bieżący kadr kończy się po najbliższym kroku, bez zapisu pliku."""
    if not progress["active"]:
        return {"cancelled": False}
    progress["cancel"] = True
    return {"cancelled": True}


@app.post("/generate")
def generate(req: GenerateRequest):
    pipe = state["pipe"]
    if req.images and not state.get("images"):
        raise HTTPException(status_code=501, detail="ten pipeline nie przyjmuje obrazów referencyjnych")
    folder = resolve_out_dir(req.out_dir)
    images = load_images(req.images)
    if req.width and req.height:
        width, height = req.width, req.height
    elif images:
        width, height = fit_size(*images[0].size)
    else:
        width, height = req.width or 1024, req.height or 1024
    seed = req.seed if req.seed is not None else random.randint(0, 2**32 - 1)
    state["last_activity"] = time.monotonic()

    extra = {"image": images} if images else {}
    with gpu_lock:
        t0 = time.time()
        progress.update(active=True, step=0, total=req.steps, started=t0, cancel=False, phase="prompt")
        print(f"[generate] start: {width}x{height}, {req.steps} kroków, cfg {req.true_cfg_scale}, "
              f"seed {seed}, referencji {len(images)}", flush=True)
        try:
            if max(width, height) > VAE_TILING_ABOVE:
                pipe.vae.enable_tiling(**VAE_TILE)
            else:
                pipe.vae.disable_tiling()
            image = pipe(
                prompt=req.prompt, negative_prompt=req.negative_prompt or " ",
                true_cfg_scale=req.true_cfg_scale, width=width, height=height,
                num_inference_steps=req.steps,
                generator=torch.Generator("cuda").manual_seed(seed),
                use_kv_cache=USE_KV_CACHE, **extra, **step_callback(req.steps),
            ).images[0]
        except torch.OutOfMemoryError:
            raise HTTPException(status_code=507, detail="brak pamięci GPU dla tej rozdzielczości "
                                                        "albo liczby referencji — zmniejsz jedno z nich")
        finally:
            przerwany = progress["cancel"]
            progress.update(active=False, cancel=False, phase="")
            free_gpu_memory()
            state["last_activity"] = time.monotonic()
        if przerwany:
            # Niedokończony kadr to szum — nie zapisujemy go jako wyniku.
            print(f"[generate] przerwane przez usera po kroku {progress['step']}/{req.steps}", flush=True)
            raise HTTPException(status_code=409, detail=f"przerwane po kroku {progress['step']}/{req.steps}")

        seconds = round(time.time() - t0, 1)
        prefix = "qwen21_ref" if images else "qwen21"
        filename = f"{prefix}_{time.strftime('%Y%m%d_%H%M%S')}_{seed}_{width}x{height}.png"
        path = os.path.join(folder, filename)
        image.save(path)
        print(f"Gotowe w {seconds} s: {path}", flush=True)

    return {"path": path, "seed": seed, "width": width, "height": height,
            "steps": req.steps, "seconds": seconds, "images": len(images)}


if __name__ == "__main__":
    server = uvicorn.Server(uvicorn.Config(app, host=HOST, port=PORT, log_level="info"))
    state["server"] = server
    server.run(sockets=[_sock])
