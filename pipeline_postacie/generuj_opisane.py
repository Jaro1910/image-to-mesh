"""Arkusz przód + tył z opisem postaci wstawionym wprost do promptu (z pominięciem filtra prompt_arkusza, który wycinał całe zdanie opisu).
Ustawienia jak 30.10: 1792×1024, 20 kroków, cfg 4,0, seed 42. Wynik: 01_qwen/generate/<id>.png, widoki przód i tył, kopie w postacie_zatwierdzone/.
    envs/trellis2/bin/python pipeline_postacie/generuj_opisane.py        Ostatnia linia: KONIEC_GENEROWANIA.
"""
import sys as _sys_sc, pathlib as _pl_sc; _sys_sc.path.insert(0, str(_pl_sc.Path(__file__).resolve().parents[1])); from sciezki import sciezka, CODE as KOD_PROGRAMU  # noqa: E402,E401 – ścieżki: configs/sciezki.json (UI ⚙ Ścieżki)
import json
import shutil
import sys
import time
from pathlib import Path

sys.path.insert(0, str(KOD_PROGRAMU / "ui"))
from kroki import qwen, wspolne  # noqa: E402

O = Path(__import__("os").environ.get("PIPELINE_OUT") or str(sciezka("output_domyslny", wymagana=True))); wspolne.output = lambda: O; wspolne.log_plik = lambda n: O / "logi" / f"{n}.log"
Z = O / "postacie_zatwierdzone"; G = O / "01_qwen" / "generate"
log = lambda t: print(time.strftime("%H:%M:%S"), t, flush=True)
P = json.loads(sciezka("szablon_postaci", wymagana=True).read_text())
qwen.USLUGA.uruchom(log)
try:
    for ID, prompt in P.items():
        s = ID.lower().replace("-", "_"); t = time.monotonic()
        qwen._wywolaj(prompt, 1792, 1024, 20, 4.0, 42, [], G, s, {"rodzaj": "generate", "manifest_id": ID, "dwa_widoki": True}, lambda k, n: None)
        w = qwen.rozetnij_arkusz(G / f"{s}.png", s)
        shutil.copy2(G / f"{s}.png", Z / f"{ID}.png"); shutil.copy2(w["przod"], Z / f"{ID}_przod.png"); shutil.copy2(w["tyl"], Z / f"{ID}_tyl.png")
        log(f"{ID}: {time.monotonic() - t:.0f} s")
finally:
    qwen.USLUGA.zatrzymaj(log)
print("KONIEC_GENEROWANIA", flush=True)
