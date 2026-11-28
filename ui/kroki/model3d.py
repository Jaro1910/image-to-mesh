"""Karta 2 – Modelowanie 3D (TRELLIS.2): obrazy -> modele 3D.

Wyniki: <output>/02_model3d/<id>/mesh.glb, preview.mp4,
po_wycieciu.png (+ po_wycieciu_tyl.png)
        <output>/02_model3d/<id>.json   raport + ocena
Partia idzie jako procesy-dzieci (scripts/trellis_partia.py, model ładowany raz na proces); ustawienie `gpu` = lista kart
(0 = 3090, 1 = 3080, 2 = 3060) – partia dzielona po równo, jeden proces na kartę, równolegle. Po partii karty są czyste.
"""
import json
import random
import subprocess
import threading
import time
from pathlib import Path

from . import qwen, wspolne

CODE = wspolne.CODE
SKRYPT = CODE / "scripts/trellis_partia.py"
TYPY = ["512", "1024", "1024_cascade", "1536_cascade"]
TRIS = [100000, 200000, 500000, 1000000]
TEKSTURY = [1024, 2048, 4096]


def _katalog() -> Path:
    return wspolne.output() / "02_model3d"


def wyniki() -> list[dict]:
    out = wspolne.output()
    if out is None:
        return []
    r = []
    for j in sorted(_katalog().glob("*.json"), key=lambda p: p.stat().st_mtime):
        d = wspolne.czytaj_json(j)
        if not d.get("id"):
            continue
        k = _katalog() / d["id"]
        d["glb"] = str(k / "mesh.glb")
        d["siatka_przed_eksportem"] = str(k / "mesh_przed_eksportem.ply") if (k / "mesh_przed_eksportem.ply").exists() else None
        d["wideo"] = str(k / "preview.mp4") if (k / "preview.mp4").exists() else None
        d["po_wycieciu"] = str(k / "po_wycieciu.png")
        d["po_wycieciu_tyl"] = str(k / "po_wycieciu_tyl.png") if (k / "po_wycieciu_tyl.png").exists() else None
        d["glowa_glb"] = str(k / "mesh_glowa.glb") if (k / "mesh_glowa.glb").exists() else None
        d["siatka_glowy_przed_eksportem"] = str(k / "mesh_glowa_przed_eksportem.ply") if (k / "mesh_glowa_przed_eksportem.ply").exists() else None
        r.append(d)
    return r


def gotowe_z_1() -> list[dict]:
    """Zaakceptowane obrazy z karty 1 (render z edycji – z tyłem, jeśli jest – oraz zaakceptowane z generowania,
    których nie przerabiano w edycji), dla których nie ma jeszcze modelu."""
    q = qwen.wyniki()
    zrobione = {d.get("zrodlo") for d in wyniki()}
    edytowane = {e.get("zrodlo") for e in q["edit"]}
    z_generate = {g["sciezka"]: g for g in q["generate"]}          # edit obrazu z części A dziedziczy jego kategorię
    r = []
    for e in q["edit"]:
        if e.get("ocena") == "zaakceptowany" and e["sciezka"] not in zrobione:
            asset = wspolne.pola_assetu(z_generate.get(e.get("zrodlo"), e))
            r.append({"id": e["id"], "obraz": e["sciezka"], "tyl": e["tyl"]["sciezka"] if e.get("tyl") else None, "skad": "edit",
                      **asset, "glowa": wspolne.wartosc("glowa", asset, {}, False)[0]})
    for g in q["generate"]:
        if g.get("ocena") == "zaakceptowany" and g["sciezka"] not in edytowane and g["sciezka"] not in zrobione:
            asset = wspolne.pola_assetu(g)
            wid = g.get("widoki") or {}                                # arkusz „dwa widoki”: przód + tył z jednej generacji
            obraz = wid["przod"] if wid.get("przod") and Path(wid["przod"]).is_file() else g["sciezka"]
            tyl = wid["tyl"] if wid.get("tyl") and Path(wid["tyl"]).is_file() else None
            if obraz in zrobione:
                continue
            r.append({"id": g["id"], "obraz": obraz, "tyl": tyl, "skad": "generate",
                      **asset, "glowa": wspolne.wartosc("glowa", asset, {}, False)[0]})
    return r


def _zwolnij_karty(karty: list, log) -> None:
    qwen.USLUGA.zatrzymaj(log)                  # tylko naszą usługę Qwen (zajmuje 3090 i 3080)
    if qwen.USLUGA.stan() != "wyłączona" and (0 in karty or 1 in karty):
        raise RuntimeError("na porcie Qwen działa usługa uruchomiona poza UI – zatrzymaj ją, TRELLIS potrzebuje tej karty")
    for k in wspolne.karty():
        if k["index"] in karty:
            obce = [p for p in k["procesy"] if p["mb"] > 1024 and p["nazwa"] != Path(SKRYPT).name and p["nazwa"] not in wspolne.PODGLADY]
            if obce:
                raise RuntimeError(f"{wspolne.KARTY_NAZWY.get(k['index'], k['index'])} zajęta: " + ", ".join(f"{p['nazwa']} ({p['mb']} MB)" for p in obce))


def uruchom(elementy: list[dict], ustawienia: dict, log, postep) -> None:
    """elementy: [{id?, obraz, tyl?, kategoria?, manifest_id?, manifest?, glowa?}], ustawienia: typ, seed,
    tris (None = wg manifestu/presetu kategorii – cel eksportu TRELLIS, czyli docelowa siatka), tex (None = wg presetu),
    tyl ('użyj'|'nie'), wideo (bool), glowa (bool – drugi przebieg na samą głowę), gpu (lista kart, domyślnie [0]).
    Kategoria i pola manifestu trafiają do raportu."""
    karty = [int(k) for k in (ustawienia.get("gpu") or [0])]
    _zwolnij_karty(karty, log)
    kat = _katalog()
    zajete = set()
    lista = []
    asset = {}
    for e in elementy:
        baza = wspolne.slug(e.get("id") or Path(e["obraz"]).stem)
        ident, n = baza, 2
        while (kat / f"{ident}.json").exists() or ident in zajete:
            ident, n = f"{baza}_{n}", n + 1
        zajete.add(ident)
        seed = ustawienia.get("seed")
        ident = e.get("nadpisz") or ident
        asset[ident] = wspolne.pola_assetu(e)
        lista.append({"id": ident, "obraz": e["obraz"],
                      "tyl": e.get("tyl") if ustawienia.get("tyl", "użyj") == "użyj" else None,
                      "typ": ustawienia["typ"], "seed": random.randint(0, 2**31 - 1) if seed is None else int(seed),
                      "tris": int(wspolne.wartosc("tris", e, ustawienia, 200000)[0]), "tex": int(wspolne.wartosc("tex", e, ustawienia, 2048)[0]),
                      "wideo": bool(ustawienia.get("wideo", True)),
                      "glowa": bool(e.get("glowa", ustawienia.get("glowa", False)))})
    podzial = wspolne.podziel_na_karty(lista, karty)
    LOG = wspolne.log_plik("trellis")
    log(f"TRELLIS: {len(lista)} obraz(ów) na {len(podzial)} kart(ach) {sorted(podzial)}, pełny log: {LOG}")
    kody = {}
    gotowe_razem = [0]

    def partia(karta, czesc):
        plik_zad = kat / f".zadanie_gpu{karta}.json"
        plik_zad.write_text(json.dumps({"katalog": str(kat), "elementy": czesc}, ensure_ascii=False))
        nazwa_k = wspolne.KARTY_NAZWY.get(karta, f"GPU {karta}")
        with open(LOG, "ab") as plik_logu:
            proces = subprocess.Popen([str(wspolne.sc("python_trellis")), "-u", str(SKRYPT), str(plik_zad)], stdout=subprocess.PIPE,
                                      stderr=plik_logu, text=True, bufsize=1, start_new_session=True,
                                      env=wspolne.env_narzedzi(CUDA_VISIBLE_DEVICES=karta))
            for linia in proces.stdout:
                if not linia.startswith("@@ "):
                    continue
                d = json.loads(linia[3:])
                if "etap" in d:
                    if d.get("id"):
                        postep(gotowe_razem[0] + 1, len(lista), f"{d['id']} – {d['etap']} [{nazwa_k}]", d["krok"], d["kroki"])
                    else:
                        log(f"[{nazwa_k}] {d['etap']}…")
                elif "gotowe" in d:
                    r = d["raport"]
                    if asset.get(d["gotowe"]):                               # kategoria i manifest idą dalej z raportem
                        wspolne.zapisz_json(kat / f"{d['gotowe']}.json", {**wspolne.czytaj_json(kat / f"{d['gotowe']}.json"), **asset[d["gotowe"]]})
                    gotowe_razem[0] += 1
                    log(f"[{gotowe_razem[0]}/{len(lista)}] gotowe: {d['gotowe']} – {r.get('trojkaty')} trójkątów, "
                        f"{sum(r['czas'].values()):.0f} s, VRAM {r.get('vram_szczyt_gb')} GB [{nazwa_k}]")
                elif "blad" in d:
                    log(f"BŁĄD [{nazwa_k}]: {d.get('id', '')}: {d['blad']}")
            proces.wait()
        plik_zad.unlink(missing_ok=True)
        kody[karta] = proces.returncode

    watki = [threading.Thread(target=partia, args=(k, cz), daemon=True) for k, cz in podzial.items()]
    for w in watki:
        w.start()
    for w in watki:
        w.join()
    zle = {k: v for k, v in kody.items() if v != 0}
    if zle:
        raise RuntimeError(f"TRELLIS zakończył się błędem na kartach {sorted(zle)} – szczegóły w {LOG}")


def powtorz(ident: str, log, postep) -> None:
    """Ten sam obraz i ustawienia, nowy seed – nadpisuje wynik."""
    d = wspolne.czytaj_json(_katalog() / f"{ident}.json")
    if not d:
        raise RuntimeError(f"brak modelu {ident}")
    uruchom([{"obraz": d["zrodlo"], "tyl": d.get("tyl"), "nadpisz": ident, **wspolne.pola_assetu(d)}],
            {"typ": d["typ"], "seed": None, "tris": d["tris_cel"], "tex": d["tekstura"], "tyl": "użyj", "wideo": d.get("wideo", True),
             "glowa": bool(d.get("glowa")), "gpu": [0]},
            log, postep)


def otworz_w_blenderze(glb: str) -> None:
    """Okno Blendera z wczytanym modelem (podgląd do obracania myszką) – scripts/blender/podglad_glb.py:
    bez kul kości z importera glTF, materiały, kadr na model."""
    wspolne.blender_okno("--python", str(CODE / "scripts/blender/podglad_glb.py"), "--", glb)


# ---------- proces 3.11.2026: ponawianie po OOM, lista seedów, grafiki postaci zatwierdzonych ----------
OOM_KOLEJNOSC = {"1536_cascade": ["1024_cascade"], "1024_cascade": ["1024_cascade", "512"], "1024": ["512"], "512": []}


def postacie_grafiki() -> list[dict]:
    """postacie_zatwierdzone/<ID>_przod.png (+ _tyl.png) – wejście TRELLIS dla postaci."""
    z = wspolne.output() / "postacie_zatwierdzone"
    return [{"id": p.name[:-10], "obraz": str(p), "tyl": str(p.with_name(p.name.replace("_przod", "_tyl"))) if p.with_name(p.name.replace("_przod", "_tyl")).exists() else None,
             "kategoria": "character", "manifest_id": p.name[:-10], "bryla": (_katalog() / wspolne.slug(p.name[:-10]) / "mesh.glb").exists()}
            for p in sorted(z.glob("*_przod.png"))] if z.exists() else []


def _odloz_stara(ident: str, log) -> None:
    m = _katalog() / ident / "mesh.glb"
    if m.exists():
        cel = m.with_name(f"mesh_stara_{time.strftime('%m%d_%H%M%S')}.glb"); m.rename(cel); log(f"{ident}: poprzednia bryła -> {cel.name}")


def uruchom_proces(elementy: list[dict], ustawienia: dict, log, postep) -> None:
    """Lista seedów (każdy do <id>_s<seed>, gdy więcej niż jeden), nadpisanie z odłożeniem starej bryły, po OOM ponowienie
    każdego elementu osobno w niższej rozdzielczości wg OOM_KOLEJNOSC (postacie: 1536 -> 1024_cascade, nigdy niżej)."""
    seedy = ustawienia.get("seedy") or [ustawienia.get("seed")]
    for seed in seedy:
        el = []
        for e in elementy:
            ident = wspolne.slug(e.get("id") or Path(e["obraz"]).stem) + (f"_s{seed}" if len(seedy) > 1 else "")
            if ustawienia.get("nadpisz"):
                _odloz_stara(ident, log)
            el.append({**e, "id": ident, "nadpisz": ident})
        start = time.time()
        uruchom(el, {**ustawienia, "seed": seed}, log, postep)
        if not ustawienia.get("ponawiaj_oom", True):
            continue
        for e in el:
            m = _katalog() / e["id"] / "mesh.glb"
            if m.exists() and m.stat().st_mtime >= start:
                continue
            postac = e.get("kategoria") in ("character", "creature")
            for typ in OOM_KOLEJNOSC.get(ustawienia["typ"], []):
                if postac and typ not in ("1536_cascade", "1024_cascade"):
                    break
                log(f"{e['id']}: brak bryły po {ustawienia['typ']} – ponowienie {typ}")
                uruchom([e], {**ustawienia, "seed": seed, "typ": typ, "gpu": [0]}, log, postep)
                if m.exists() and m.stat().st_mtime >= start:
                    break
            else:
                pass
            if not (m.exists() and m.stat().st_mtime >= start):
                log(f"{e['id']}: BEZ BRYŁY po ponowieniach")
