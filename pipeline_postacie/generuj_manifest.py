"""Qwen: obrazy z poprawionego manifestu (pole „widok”: pojedynczy = jeden obraz 3/4, dwa = arkusz lewy | prawy cięty na _A i _B),
referencja tylko tam, gdzie jest „obraz_referencji”. Ustawienia jak ostatnie przebiegi 31.10: 20 kroków, cfg 4,0, seed 42.
Wznawialny: gotowe obrazy pomijane.

    envs/trellis2/bin/python pipeline_postacie/generuj_manifest.py <manifest.json>        Ostatnia linia: KONIEC_MANIFESTU.
Wynik: 01_qwen/generate/<id>.png + .json, przy dwóch widokach 01_qwen/widoki/<id>_A.png i _B.png.
"""
import sys as _sys_sc, pathlib as _pl_sc; _sys_sc.path.insert(0, str(_pl_sc.Path(__file__).resolve().parents[1])); from sciezki import sciezka, CODE as KOD_PROGRAMU  # noqa: E402,E401 – ścieżki: configs/sciezki.json (UI ⚙ Ścieżki)
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(KOD_PROGRAMU / "ui"))
from kroki import qwen, wspolne  # noqa: E402

O = Path(__import__("os").environ.get("PIPELINE_OUT") or str(sciezka("output_domyslny", wymagana=True))); wspolne.output = lambda: O; wspolne.log_plik = lambda n: O / "logi" / f"{n}.log"
G = O / "01_qwen" / "generate"; G.mkdir(parents=True, exist_ok=True)
log = lambda t: print(time.strftime("%H:%M:%S"), t, flush=True)
A = json.loads(Path(sys.argv[1]).read_text())["assets"]
bledy = []
qwen.USLUGA.uruchom(log)
try:
    for n, a in enumerate(A, 1):
        s = wspolne.slug(a["id"])
        if (G / f"{s}.png").exists():
            continue
        w, h = (int(x) for x in a["resolution"].split("x")); ref = [a["obraz_referencji"]] if a.get("obraz_referencji") else []
        t = time.monotonic()
        try:
            z = qwen._wywolaj(a["prompt"], w, h, 20, 4.0, 42, ref, G, s, {"rodzaj": "generate", "manifest_id": a["id"], "kategoria": a.get("category"),
                              "widok": a["widok"], "manifest": "manifest_uzupelnienia_poprawiony.json"}, lambda k, m: None)
            if a["widok"] == "dwa":
                z["widoki"] = qwen.rozetnij_w_polowie(G / f"{s}.png", s); wspolne.zapisz_json(G / f"{s}.json", z)
            log(f"[{n}/{len(A)}] {a['id']} ({a['widok']}, {w}x{h}{', ref' if ref else ''}): {time.monotonic() - t:.0f} s")
        except Exception as e:  # noqa: BLE001
            bledy.append(a["id"]); log(f"[{n}/{len(A)}] BŁĄD {a['id']}: {e}")
finally:
    qwen.USLUGA.zatrzymaj(log)
log(f"błędy: {bledy}")
print("KONIEC_MANIFESTU", flush=True)
