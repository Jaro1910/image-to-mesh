"""Tekstura jednej postaci z zaakceptowanych grafik, skryptami z skrypty/ (bez ich zmian), bez korekty koloru (KOLOR=0).

    envs/trellis2/bin/python pipeline_postacie/przebieg_postaci.py <ID> [--gora <plik>] [--bez_gory] [--bez_upscale] [--kolor]

Wejście: zaakceptowane/<ID>/ (przód, tył, profile, góra, mesh.glb); --gora: grafika góry spoza zaakceptowanych (test).
Wynik: 05_tekstury/4w_czysty/<slug>/<slug>_tekstura.glb, _tekstura_4k.png, grafiki_po_dopasowaniu.png, podglad_tekstura.png.
Kroki: bryła we wzroście i wzorce -> powiększenie x4 -> wypełnienie tła przodu i tyłu -> nos bryły -> dociągnięcie profili i góry do obrysu -> przód i tył -> tekstura -> podgląd.
Ostatnia linia: KONIEC_TEKSTURY albo BLAD_TEKSTURY.
"""
import sys as _sys_sc, pathlib as _pl_sc; _sys_sc.path.insert(0, str(_pl_sc.Path(__file__).resolve().parents[1])); from sciezki import sciezka, CODE as KOD_PROGRAMU  # noqa: E402,E401 – ścieżki: configs/sciezki.json (UI ⚙ Ścieżki)
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

CODE = KOD_PROGRAMU; S = Path(__file__).resolve().parent; BL = str(sciezka("blender", wymagana=True))
OUT = Path(__import__("os").environ.get("PIPELINE_OUT") or str(sciezka("output_domyslny", wymagana=True))); TU = S   # folder output z programu (UI) albo domyślny
COMFY = str(sciezka("python_comfyui", wymagana=True)); PY = sys.executable; PY_MP = str(sciezka("python_mediapipe", wymagana=True))     # MediaPipe osobno: w envs/trellis2 psuł OpenCV
A = sys.argv[1:]; ID = A[0]; GORA = A[A.index("--gora") + 1] if "--gora" in A else None; BEZ_GORY = True; BEZ_UPSCALE = "--bez_upscale" in A; KOLOR = "--kolor" in A
if BEZ_GORY:
    os.environ["TEKSTURA_BEZ_GORY"] = "1"
s = ID.lower().replace("-", "_"); Z = next((OUT / d / ID for d in ("zaakceptowane", "zatwierdzone") if (OUT / d / ID).is_dir()), OUT / "zaakceptowane" / ID); K = OUT / "05_tekstury" / (A[A.index("--wyjscie") + 1] if "--wyjscie" in A else "4w_kolor" if KOLOR else "4w_bez_upscale" if BEZ_UPSCALE else "4w_bez_gory" if BEZ_GORY else "4w_czysty") / s; K.mkdir(parents=True, exist_ok=True)
WZROST = float(os.environ["WZROST_M"]) if os.environ.get("WZROST_M") else json.loads(sciezka("tabela_wzrostu", wymagana=True).read_text()).get(ID, 1.70)   # program podaje wzrost nowych postaci


def krok(nazwa, cmd, env=None):
    t = time.monotonic(); r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, cwd=str(K), env={**os.environ, **(env or {})})
    (K / "przebieg.log").open("a").write(f"=== {nazwa} kod {r.returncode}\n{r.stdout[-3000:]}\n{r.stderr[-3000:]}\n")
    w = next((x for x in r.stdout.splitlines() if x.startswith("@@")), "")
    print(time.strftime("%H:%M:%S"), nazwa, f"{time.monotonic() - t:.0f} s", w[:230], flush=True)
    if r.returncode:
        print("BŁĄD", nazwa, (r.stderr or r.stdout)[-600:], flush=True); print("BLAD_TEKSTURY", flush=True); sys.exit(1)


def zrodlo(v):
    """Profil zaakceptowany, a jeśli go nie ma: wygenerowany, ze sprawdzonym kierunkiem."""
    a = Z / f"{ID}_{v}_qwen.png"
    return a if a.exists() else OUT / "05_tekstury" / "4widoki" / s / "qwen_boki" / f"{v}_qwen_ok.png"


def zdj(n):
    """Zaakceptowane, a jeśli ich nie ma: postacie_zatwierdzone (nowe bryły jeszcze nieocenione)."""
    a = Z / n
    return a if a.exists() else OUT / "postacie_zatwierdzone" / n


BRYLA = Z / "mesh.glb" if (Z / "mesh.glb").exists() else OUT / "02_model3d" / s / "mesh.glb"
wejscia = {f"{ID}_przod.png": zdj(f"{ID}_przod.png"), f"{ID}_tyl.png": zdj(f"{ID}_tyl.png"),
           "profil_lewy_qwen.png": zrodlo("profil_lewy"), "profil_prawy_qwen.png": zrodlo("profil_prawy"),
           }
if "--profil_prawy" in A:
    wejscia["profil_prawy_qwen.png"] = Path(A[A.index("--profil_prawy") + 1])
for n, z in wejscia.items():                  # źródło każdego wejścia w logu (przyjęte profile z Z, inaczej surowe z Qwena)
    print(time.strftime("%H:%M:%S"), "wejscie", n, "<-", z, time.strftime("(%d.%m %H:%M)", time.localtime(z.stat().st_mtime)) if z.exists() else "BRAK", flush=True)
    if not z.exists():
        print("BŁĄD wejscie", n, "– brak pliku", z, flush=True); print("BLAD_TEKSTURY", flush=True); sys.exit(1)
    shutil.copy2(z, K / n)
glb = K / f"{s}_wzrost.glb"
krok("bryla_wzorce", [BL, "-b", "--factory-startup", "--python-exit-code", "1", "--python", TU / "bryla_wzrost.py", "--", BRYLA, WZROST, K, glb])
kadr = json.loads((K / "kadr.json").read_text())["kadr_m"]
if BEZ_UPSCALE:          # oryginalne obrazy pod nazwami, których oczekują kolejne kroki
    for n in wejscia:
        shutil.copy2(K / n, K / (n[:-4] + "_4k.png"))
else:
    krok("upscale", ["flock", str(sciezka("tmp", wymagana=True) / "upscale.lock"), COMFY, "-I", S / "upscale_seedvr2.py", K, *[K / n for n in wejscia]], {"CUDA_VISIBLE_DEVICES": "0", "PYTORCH_CUDA_ALLOC_CONF": "expandable_segments:True"})
for v in ("przod", "tyl"):
    krok(f"wypelnij_{v}", [COMFY, "-I", S / "wypelnij.py", K / f"{ID}_{v}_4k.png", K / f"{ID}_{v}_wyp.png"])
bez_gpu = {"CUDA_VISIBLE_DEVICES": ""}
krok("nos", [BL, "-b", "--factory-startup", "--python-exit-code", "1", "-t", "6", "--python", S / "nos_bryly.py", "--", glb, kadr, K / "nos_przod.json"], bez_gpu)
if KOLOR:
    krok("kolor", [PY, "-I", S / "kolor_material.py", K, ID])
DOCIAGNIJ = A[A.index("--dociagniecie") + 1] if "--dociagniecie" in A else "auto"   # auto | zawsze | nigdy
krok("dociagniecie", [PY, "-I", S / "dopasuj_boki.py", K, ID], {"KOLOR": "1" if KOLOR else "0", "DOCIAGNIJ": DOCIAGNIJ})
krok("przod_tyl", [PY_MP, "-I", S / "krok3_przod_tyl.py", K, ID])
krok("maska_twarzy", [PY_MP, S / "maska_twarzy.py", K])
wy = K / f"{s}_tekstura.glb"
krok("tekstura", [BL, "-b", "--factory-startup", "--python-exit-code", "1", "-t", "12", "--python", S / "tekstura_tlo.py", "--", s], {**bez_gpu, "KATALOG_4W": str(K.parent)})
krok("podglad", [BL, "-b", "--factory-startup", "--python-exit-code", "1", "--python", S / "podglad_tekstury.py", "--", wy, K / "podglad_tekstura.png", ID], bez_gpu)
print("KONIEC_TEKSTURY", flush=True)
