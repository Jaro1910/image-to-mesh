"""Dopasowanie 6 widoków postaci do bryły i tekstura (metoda autora 1.11.2026) – jedna postać.

    envs/trellis2/bin/python scripts/tekstury_4w/dopasuj_postac.py <ID>        (np. NPC-GL-01)

Wejście: postacie_zatwierdzone/<ID>_przod.png, _tyl.png; 05_tekstury/4widoki/<slug>/qwen_boki/{profil_lewy,profil_prawy,gora,dol}_qwen[_s7].png;
wzorce wzorzec_<widok>.png i <slug>_wzrost.glb (render bryły we wzroście) w 05_tekstury/4widoki/<slug>/.
Kroki: upscale x4 -> wypełnienie tła -> wpasowanie afiniczne (rejestruj_widok.py) -> rozciągnięcie do sylwetki bryły, gdy IoU < 0,98
(rozciagnij_widok.py) -> tekstura warstwami z 6 widoków (tekstura_tlo.py) -> podgląd. Kolor dopasowany wcześniej na plikach PNG, tu bez przeliczania.
Nic nie generuje (Qwen/TRELLIS) – braki tylko zgłasza.
Wynik: 05_tekstury/4widoki/<slug>/<widok>_rej.png (+_odl), <slug>_tekstura.glb, dopasowanie.json, podglad_widoki.jpg, podglad_tekstura.png
"""
import sys as _sys_sc, pathlib as _pl_sc; _sys_sc.path.insert(0, str(_pl_sc.Path(__file__).resolve().parents[2])); from sciezki import sciezka, CODE as KOD_PROGRAMU  # noqa: E402,E401 – ścieżki: configs/sciezki.json (UI ⚙ Ścieżki)
import json
import os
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
OUT = Path(__import__("os").environ.get("PIPELINE_OUT") or str(sciezka("output_domyslny", wymagana=True))); wspolne.output = lambda: OUT
CEL_IOU = 0.98
WIDOKI = ("przod", "tyl", "profil_lewy", "profil_prawy", "gora", "dol")


def run(cmd, env=None):
    r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, env=env)
    return r.returncode, r.stdout, r.stderr


def wynik(o):
    l = next((x for x in o.splitlines() if x.startswith("@@")), None)
    return json.loads(l[3:]) if l else None


ID = sys.argv[1]; s = wspolne.slug(ID)
K = OUT / "05_tekstury" / "4widoki" / s
T0 = time.monotonic(); R = {"id": ID, "widoki": {}, "czasy_s": {}}

# źródła (tylko grafiki Qwen) – profile: wszystkie warianty (seed 42 i _s7), zostaje ten z lepszym IoU po wpasowaniu
zrodla = {"przod": [OUT / "postacie_zatwierdzone" / f"{ID}_przod.png"], "tyl": [OUT / "postacie_zatwierdzone" / f"{ID}_tyl.png"]}
for v in WIDOKI[2:]:
    zrodla[v] = [p for p in (K / "qwen_boki" / f"{v}_qwen.png", K / "qwen_boki" / f"{v}_qwen_s7.png") if p.exists()]
brak = [v for v, l in zrodla.items() if not l] + [f"wzorzec_{v}" for v in WIDOKI if not (K / f"wzorzec_{v}.png").exists()] + ([] if (K / f"{s}_wzrost.glb").exists() else ["wzrost.glb"])
if brak:
    print("@@", json.dumps({"id": ID, "blad": "brak wejścia", "brak": brak}, ensure_ascii=False)); sys.exit(1)

# 1. upscale x4 (RTX 3060) + wypełnienie tła – tylko brakujące
t = time.monotonic()
wsz = [p for l in zrodla.values() for p in l]
do_up = [p for p in wsz if not (K / f"{p.stem}_4k.png").exists()]
if do_up:
    kod, o, e = run([COMFY, "-I", TU / "upscale.py", K, *do_up], env={**wspolne.env_narzedzi(CUDA_VISIBLE_DEVICES=os.environ.get("UPSCALE_GPU", "0")), "PYTORCH_CUDA_ALLOC_CONF": "expandable_segments:True"})   # RealESRGAN na 3090 (3060 dzieli z Blenderem)
    if kod:
        print("@@", json.dumps({"id": ID, "blad": "upscale: " + e[-300:]})); sys.exit(1)
with ThreadPoolExecutor(4) as ex:
    list(ex.map(lambda p: run([COMFY, "-I", TU / "wypelnij.py", K / f"{p.stem}_4k.png", K / f"{p.stem}_wyp.png"]),
                [p for p in wsz if not (K / f"{p.stem}_wyp.png").exists()]))
R["czasy_s"]["upscale_wypelnienie"] = round(time.monotonic() - t, 1)


# nos bryły w kadrze przodu (do dopasowania twarzy po czubku nosa)
kadr = json.loads((K / "kadr.json").read_text()).get("kadr_m", 2.0) if (K / "kadr.json").exists() else 2.0
kod, o, e = run([wspolne.BLENDER, "-b", "--factory-startup", "--python", TU / "nos_bryly.py", "--", K / f"{s}_wzrost.glb", kadr, K / "nos_przod.json"])
NOS = wynik(o)
R["nos_bryly"] = NOS


# 2. wpasowanie afiniczne (każdy wariant), 3. rozciągnięcie poniżej celu
def dopasuj(v):
    tryb = {"przod": ["--ramka"] + (["--nos", str(NOS["u"]), str(NOS["v"])] if NOS else ["--twarz"]), "tyl": ["--ramka"]}.get(v, ["--wiersze"])
    kand = []
    for p in zrodla[v]:
        wy = K / f"{v}_rej_{p.stem}.png"
        kod, o, e = run([PY, "-I", TU / "rejestruj_widok.py", K / f"wzorzec_{v}.png", K / f"{p.stem}_4k.png", K / f"{p.stem}_wyp.png", wy, K / f"podglad_{v}_{p.stem}.jpg", *tryb])
        w = wynik(o) if not kod else None
        kand.append((w["iou"] if w else -1, p, wy, w or {"blad": e[-200:]}))
    iou0, p, wy, w = max(kand, key=lambda k: k[0])
    info = {"zrodlo": p.name, "wpasowanie": w}
    rej = K / f"{v}_rej.png"
    if iou0 >= 0 and iou0 < CEL_IOU:
        kod, o, e = run([PY, "-I", TU / "rozciagnij_widok.py", K / f"wzorzec_{v}.png", wy, Path(str(wy).replace(".png", "_odl.png")), rej, K / f"podglad_{v}_rozciagniecie.jpg", "--cel", str(CEL_IOU)])
        info["rozciagniecie"] = wynik(o) if not kod else {"blad": e[-200:]}
    else:
        for src, dst in ((wy, rej), (Path(str(wy).replace(".png", "_odl.png")), K / f"{v}_rej_odl.png")):
            if src.exists():
                dst.write_bytes(src.read_bytes())
    info["iou_koncowe"] = (info.get("rozciagniecie") or {}).get("iou", iou0)
    return v, info


t = time.monotonic()
with ThreadPoolExecutor(3) as ex:
    for v, info in ex.map(dopasuj, WIDOKI):
        R["widoki"][v] = info
R["czasy_s"]["wpasowanie_rozciagniecie"] = round(time.monotonic() - t, 1)

# 4. tekstura z 6 widoków (Blender bez okna, wypalanie CPU)
t = time.monotonic()
env = {**os.environ, "WIDOKI_6": "1", "CUDA_VISIBLE_DEVICES": "2"}; env.pop("TEKSTURA_NORMALIZUJ", None)
kod, o, e = run([wspolne.BLENDER, "-b", "--factory-startup", "--python", TU / "tekstura_tlo.py", "--", s], env=env)
R["tekstura"] = wynik(o) if not kod else {"blad": (e or o)[-400:]}
R["czasy_s"]["tekstura"] = round(time.monotonic() - t, 1)

# 5. podglądy: widoki i bryła z teksturą
t = time.monotonic()
kod, o, e = run([PY, "-I", TU / "podglad_dopasowania.py", str(K), ID])
R["podglad"] = wynik(o) if not kod else {"blad": e[-200:]}
if (K / f"{s}_tekstura.glb").exists():
    kod, o, e = run([wspolne.BLENDER, "-b", "--factory-startup", "--python", TU / "podglad_tekstury.py", "--", K / f"{s}_tekstura.glb", K / "podglad_tekstura.png", ID])
    run([PY, "-I", TU / "montaz.py", K / "podglad_tekstura.png", ID, *[f"{K}/podglad_tekstura_{n}.png:{n}" for n in ("przod_skos", "tyl_skos", "bok_z_gory", "twarz_skos", "twarz_profil")]])
R["czasy_s"]["podglad"] = round(time.monotonic() - t, 1)
R["razem_s"] = round(time.monotonic() - T0, 1)
wspolne.zapisz_json(K / "dopasowanie.json", R)
print("@@", json.dumps({"id": ID, "iou": {v: R["widoki"][v].get("iou_koncowe") for v in WIDOKI},
                        "tekstura": "ok" if (K / f"{s}_tekstura.glb").exists() else R.get("tekstura"), "czasy_s": R["czasy_s"], "razem_s": R["razem_s"]}, ensure_ascii=False))
