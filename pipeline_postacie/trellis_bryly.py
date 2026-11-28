"""TRELLIS: nowe bryły postaci na RTX 3090, najpierw 1536_cascade, przy niepowodzeniu 1024_cascade. Nic niżej. Istniejących brył nie nadpisuje.

    envs/trellis2/bin/python pipeline_postacie/trellis_bryly.py ID ...

Wejście: postacie_zatwierdzone/<ID>_przod.png, _tyl.png. Wynik: 02_model3d/<id>/mesh.glb + <id>.json. Ostatnia linia: KONIEC_TRELLIS.
"""
import sys as _sys_sc, pathlib as _pl_sc; _sys_sc.path.insert(0, str(_pl_sc.Path(__file__).resolve().parents[1])); from sciezki import sciezka, CODE as KOD_PROGRAMU  # noqa: E402,E401 – ścieżki: configs/sciezki.json (UI ⚙ Ścieżki)
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(KOD_PROGRAMU / "ui"))
from kroki import model3d, wspolne  # noqa: E402

O = Path(__import__("os").environ.get("PIPELINE_OUT") or str(sciezka("output_domyslny", wymagana=True))); wspolne.output = lambda: O; Z = O / "postacie_zatwierdzone"
IDS = sys.argv[1:]
wspolne.log_plik = lambda n: (O / "logi" / f"{n}.log")


def log(t):
    print(time.strftime("%H:%M:%S"), t, flush=True)


def jest(i):
    return (O / "02_model3d" / wspolne.slug(i) / "mesh.glb").exists()


def el(lista):
    return [{"id": wspolne.slug(i), "nadpisz": wspolne.slug(i), "obraz": str(Z / f"{i}_przod.png"), "tyl": str(Z / f"{i}_tyl.png"), "kategoria": "character", "manifest_id": i, "manifest": {}} for i in lista]


def run(lista, typ):
    log(f"=== {typ}, RTX 3090: {len(lista)} postaci: {lista} ===")
    try:
        model3d.uruchom(el(lista), {"typ": typ, "seed": 42, "tris": None, "tex": 4096, "gpu": [0], "tyl": "użyj", "wideo": False, "glowa": False}, log, lambda *a: None)
    except Exception as e:  # noqa: BLE001
        log(f"{typ}: wyjątek: {e}")


lista = [i for i in IDS if not jest(i)]
run(lista, "1536_cascade")
slabe = [i for i in lista if not jest(i)]
wynik = {i: "1536_cascade" for i in lista if i not in slabe}
if slabe:
    run(slabe, "1024_cascade")
    wynik.update({i: "1024_cascade" for i in slabe if jest(i)})
log(f"jakość: {wynik}")
log(f"BEZ BRYŁY: {[i for i in IDS if not jest(i)]}")
print("KONIEC_TRELLIS", flush=True)
