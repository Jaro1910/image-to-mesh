"""Karta 3 – przygotowanie przedmiotów i modułów z manifestu (proces 3.11.2026): wymiary z pola size_cm (W × D × H cm).

Tryby: „jak w podglądzie” – skala jednakowa, bryła mieści się w wysokości i długości; „leżący” – skala wg długości;
„dokładne” – każda oś osobno do W × D × H (moduły), opcjonalnie położenie najdłuższej osi na X, piwot w dolnym rogu (jak ściany)
albo w środku podstawy. Opcjonalnie najpierw usunięcie oderwanych kawałków (zostaje największa część i części >= próg).
Wynik: 03_clean/<slug>/<slug>.glb + 03_clean/<slug>.json (format karty 3 – akceptacja ✔, potem eksport w karcie 7)."""
import json
import re
import shutil
import subprocess
import time
from pathlib import Path

from . import wspolne

PROCES = wspolne.CODE / "scripts/proces"


def czytaj(manifest: str) -> list[dict]:
    o = wspolne.output(); A = json.loads(Path(manifest).read_text())["assets"]; r = []
    for a in A:
        s = wspolne.slug(a["id"]); m = o / "02_model3d" / s / "mesh.glb"
        if not m.exists():
            continue
        j = wspolne.czytaj_json(o / "03_clean" / f"{s}.json")
        r.append({"id": a["id"], "slug": s, "nazwa": a.get("name"), "grupa": a.get("group"), "size_cm": a.get("size_cm"), "widok": a.get("widok"),
                  "mesh": str(m), "przygotowany": j.get("wymiary_cm"), "tryb": j.get("tryb"), "ocena": j.get("ocena"),
                  "glb": str(o / "03_clean" / s / f"{s}.glb") if j else None})
    return r


def _wym(size: str) -> list[float]:
    return [float(v.replace(",", ".")) for v in re.findall(r"\d+(?:[.,]\d+)?", size or "")[:3]]


def uruchom(manifest: str, elementy: list[dict], log, postep) -> None:
    """elementy: [{id, tryb: jak_podglad|lezacy|dokladne, piwot: srodek|rog, polozyc: bool, obrot: 0|90, wyspy: próg|None, size_cm?: "W × D × H"}]"""
    o = wspolne.output(); A = {a["id"]: a for a in json.loads(Path(manifest).read_text())["assets"]}
    for n, e in enumerate(elementy, 1):
        i = e["id"]; a = A[i]; s = wspolne.slug(i); cel = o / "03_clean" / s; cel.mkdir(parents=True, exist_ok=True); wy = cel / f"{s}.glb"
        we = o / "02_model3d" / s / "mesh.glb"; env = wspolne.env_narzedzi(MANIFEST=manifest)
        if e.get("wyspy"):
            tmp = cel / "_wyspy.glb"
            subprocess.run([str(wspolne.BLENDER), "-b", "--factory-startup", "--python", str(PROCES / "usun_wyspy.py"), "--", str(we), str(tmp), str(e["wyspy"])], capture_output=True, env=env)
            we = tmp
        W, D, H = _wym(e.get("size_cm") or a.get("size_cm"))
        if e.get("tryb") == "dokladne":
            c = [str(PROCES / "przygotuj_modul.py"), "--", str(we), str(wy), i, str(W), str(D), str(H), e.get("piwot", "srodek"), "1" if e.get("polozyc") else "0"]
        else:
            c = [str(PROCES / "przygotuj_manifest.py"), "--", str(we), str(wy), i, str(e.get("obrot", 0)), "jak_podglad" if e.get("tryb") != "lezacy" else "x"]
        w = subprocess.run([str(wspolne.BLENDER), "-b", "--factory-startup", "--python", *c], capture_output=True, text=True, env=env)
        (cel / "_wyspy.glb").unlink(missing_ok=True)
        l = next((x for x in w.stdout.splitlines() if x.startswith("@@")), None)
        if not l or not wy.exists():
            log(f"[{n}/{len(elementy)}] {i}: BŁĄD przygotowania {(w.stderr or '')[-200:]}"); continue
        r = json.loads(l[3:]); wym = r.get("wymiary_cm") or r.get("wynik_cm")
        obraz = o / "01_qwen/generate" / f"{s}.png"
        if obraz.exists():
            shutil.copy2(obraz, cel / "podglad.png")
        wspolne.zapisz_json(o / "03_clean" / f"{s}.json", {"id": s, "manifest_id": i, "kategoria": a.get("category"), "manifest": a, "zrodlo": str(o / "02_model3d" / s / "mesh.glb"),
                                                         "pliki": {"glb": {"plik": f"{s}.glb"}}, "wymiary_cm": wym, "tryb": e.get("tryb"), "ustawienia": e, "ocena": None,
                                                         "utworzono": time.strftime("%Y-%m-%d %H:%M:%S")})
        log(f"[{n}/{len(elementy)}] {i}: manifest {a.get('size_cm')} -> bryła {wym} cm ({e.get('tryb')})"); postep(n, len(elementy), i, 1, 1)
