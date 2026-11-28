"""Obrazy do tekstury z 4 widoków dla jednej postaci: upscale x4, wypełnienie tła, dopasowanie do wzorców.

    envs/trellis2/bin/python scripts/tekstury_4w/przygotuj_postac.py <id>      (np. npc_gl_02)

Wejście (<output>/05_tekstury/4widoki/<id>/): wzorzec_*.png i qwen_boki/profil_*_qwen[_s7].png z profile_partia.py,
przód i tył z 01_qwen/widoki/<id>_{przod,tyl}.png.
Wynik: <widok>_rej.png + <widok>_rej_odl.png dla 4 widoków (wejście tekstura_warstwy.py), przygotowanie.json (IoU, czasy).
"""
import sys as _sys_sc, pathlib as _pl_sc; _sys_sc.path.insert(0, str(_pl_sc.Path(__file__).resolve().parents[2])); from sciezki import sciezka, CODE as KOD_PROGRAMU  # noqa: E402,E401 – ścieżki: configs/sciezki.json (UI ⚙ Ścieżki)
import json
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "ui"))
from kroki import wspolne  # noqa: E402

TU = Path(__file__).resolve().parent
PY = str(wspolne.CODE / "envs/trellis2/bin/python")
COMFY = str(sciezka("python_comfyui", wymagana=True))
OUT = wspolne.output()


def uruchom(cmd, env=None):
    r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, env=env)
    return r.returncode, r.stdout, r.stderr


def wynik(o):
    linia = next((l for l in o.splitlines() if l.startswith("@@")), None)
    return json.loads(linia[3:]) if linia else None


i = sys.argv[1]
K = OUT / "05_tekstury" / "4widoki" / i
czasy = {}
# profil: lepsza z prób Qwena wg raportu partii (jeśli jest), inaczej seed 42
rap = OUT / "05_tekstury" / "4widoki" / "raport_profili.json"
seedy = json.loads(rap.read_text())["postacie"].get(i, {}) if rap.exists() else {}
zrodla = {"przod": OUT / "01_qwen/widoki" / f"{i}_przod.png", "tyl": OUT / "01_qwen/widoki" / f"{i}_tyl.png"}
import os
PROFILE = ("profil_lewy", "profil_prawy") + (("gora",) if os.environ.get("WIDOKI_6") else ())
for v in PROFILE:
    prz = "_s7" if seedy.get(v, {}).get("seed") == 7 else ""
    zrodla[v] = K / "qwen_boki" / f"{v}_qwen{prz}.png"
brak = [str(p) for p in zrodla.values() if not p.exists()]
if brak:
    sys.exit(f"brak plików: {brak}")

t = time.monotonic()
do_upscale = [p for p in zrodla.values() if not (K / f"{p.stem}_4k.png").exists()]
if do_upscale:
    kod, o, e = uruchom([COMFY, "-I", TU / "upscale.py", K, *do_upscale], env={**wspolne.env_narzedzi(CUDA_VISIBLE_DEVICES=2)})
    if kod:
        sys.exit(f"upscale: {e[-500:]}")
czasy["upscale"] = time.monotonic() - t

t = time.monotonic()
with ThreadPoolExecutor(4) as ex:
    list(ex.map(lambda p: uruchom([COMFY, "-I", TU / "wypelnij.py", K / f"{p.stem}_4k.png", K / f"{p.stem}_wyp.png"]),
                [p for p in zrodla.values() if not (K / f"{p.stem}_wyp.png").exists()]))
czasy["wypelnienie"] = time.monotonic() - t

t = time.monotonic()


def rejestruj(v):
    p = zrodla[v]
    tryb = {"przod": ["--ramka", "--twarz"], "tyl": ["--ramka"]}.get(v, ["--wiersze"])
    kod, o, e = uruchom([PY, "-I", TU / "rejestruj_widok.py", K / f"wzorzec_{v}.png", K / f"{p.stem}_4k.png", K / f"{p.stem}_wyp.png",
                         K / f"{v}_rej.png", K / f"podglad_{v}.jpg", *tryb])
    return v, (wynik(o) if not kod else {"blad": e[-300:]})


with ThreadPoolExecutor(4) as ex:
    rej = dict(ex.map(rejestruj, zrodla))
czasy["dopasowanie"] = time.monotonic() - t
wspolne.zapisz_json(K / "przygotowanie.json", {"widoki": rej, "zrodla": {k: str(v) for k, v in zrodla.items()},
                                               "czasy_s": {k: round(v, 1) for k, v in czasy.items()}})
print("@@", json.dumps({"widoki": rej, "czasy_s": {k: round(v, 1) for k, v in czasy.items()}}, ensure_ascii=False))
