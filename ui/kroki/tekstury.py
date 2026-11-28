"""Karta 5 – Tekstury.

Postacie (szkielet z karty 4, arkusz przód + tył z karty 1, wzrost w configs/wzrost_postaci.json) – tekstura z 4 widoków
(tryb „4widoki”, metoda zatwierdzona 28.10.2026), dwa tory naraz, paczki po 10 postaci:
  tor 1 – RTX 3090 + 3080: Qwen edit dorabia profil lewy i prawy (scripts/tekstury_4w/profile_partia.py: wzorce, Qwen,
          pokrycie sylwetki, druga próba seedem 7 poniżej 98 %, na koniec paczki Qwen zatrzymany)
  tor 2 – RTX 3060 + procesor, paczka po paczce zaraz po torze 1: przygotuj_postac.py (upscale, wypełnienie, dopasowanie)
          -> Blender bez okna tekstura_tlo.py (warstwy TRELLIS -> profile -> tył -> przód, wypalenie na CPU)
          -> podgląd przód | bok | tył (Cycles CPU)
  Wyniki: <output>/05_tekstury/4widoki/<id>/<id>_tekstura.glb (+ _tekstura_4k.png, podglad.png), raport <output>/05_tekstury/<id>.json
  Blender z oknem musi być wyłączony, dopóki tor 1 pracuje (ekrany na 3090 – Qwen dostaje brak pamięci).

Pozostałe modele: teksturowanie potokiem TRELLIS.2 (MIT), zawsze w całości, na 1–3 kartach równolegle. Etap cięcia na części
i osobnego teksturowania każdej z nich usunięty (autor 1.11.2026: psuł bryłę, tekstury marnej jakości).

Wejście: zaakceptowane modele ze szkieletem z karty 4 oraz zaakceptowane modele z karty 3 bez szkieletu.
Przebieg per model: wycinek referencji (wycinki.py) -> RealESRGAN x4 (wyostrz.py, spandrel z ComfyUI) -> trellis_tekstury.py
(model ładowany raz na kartę) -> sklej_czesci.py (matowienie, przypięcie szkieletu z karty 4, podgląd, GLB/FBX).
Wyniki: <output>/05_tekstury/<id>/<id>.glb (.fbx), podglad.png, raport.json, _czesci/ (wycinek)
        <output>/05_tekstury/<id>.json   raport + ocena (dla UI)
"""
import json
import shutil
import subprocess
import threading
import time
from pathlib import Path

from . import clean, model3d, szkielet, wspolne

CODE = wspolne.CODE
WYCINKI = CODE / "scripts/wycinki.py"
WYOSTRZ = CODE / "scripts/wyostrz.py"
TEKSTURUJ = CODE / "scripts/trellis_tekstury.py"
SKLEJ = CODE / "scripts/blender/sklej_czesci.py"              # model w całości (bez szkieletu)
TEX_CZESC = 2048             # tekstura jednej części (5 części ≈ więcej niż 4096 na całość)
TEX_CALY = 4096
ROZMIAR_WYCINKA = 1024
TU_4W = CODE / "scripts/tekstury_4w"
PODGLAD_4W = CODE / "scripts/blender/podglad_postaci.py"
SKALUJ = CODE / "scripts/blender/skaluj_postac.py"
def _wzrosty() -> dict:
    return {k: v for k, v in wspolne.czytaj_json(wspolne.sc("tabela_wzrostu")).items() if not k.startswith("_") and isinstance(v, (int, float))}
PACZKA_4W = 10
KARTY_QWEN = (0, 1)
KARTA_TLA = 2                                                  # RTX 3060 – przygotowanie obrazów i Blender bez okna


def _katalog() -> Path:
    return wspolne.output() / "05_tekstury"


def _katalog_4w(ident: str) -> Path:
    return _katalog() / "4widoki" / ident


def _rejestruj_4w() -> None:
    """Tekstury z 4 widoków zrobione poza kartą 5 (kolejki w terminalu) – raport 05_tekstury/<id>.json, żeby dało się je ocenić."""
    rigi = {s["id"]: s for s in szkielet.wyniki()}
    for g in _katalog().glob("4widoki/*/*_tekstura.glb"):
        ident = g.parent.name
        if g.name == f"{ident}_tekstura.glb" and ident in rigi and not (_katalog() / f"{ident}.json").exists():
            _raport_4w(ident, rigi[ident], {})


def _raport_4w(ident: str, s: dict, dodatki: dict) -> dict:
    """Raport tekstury z 4 widoków w formacie karty 5 (wyniki(), ocena, eksport w karcie 7)."""
    K = _katalog_4w(ident)
    glb = K / f"{ident}_tekstura.glb"
    prz = wspolne.czytaj_json(K / "przygotowanie.json").get("widoki") or {}
    profile = (wspolne.czytaj_json(K.parent / "raport_profili.json").get("postacie", {}).get(ident)   # wybrana próba Qwena
               or {v: {"iou": (prz.get(v) or {}).get("iou")} for v in ("profil_lewy", "profil_prawy")})
    rap = {"id": ident, "katalog": str(K), "tryb": "4widoki", "rodzaj": "szkielet", "model": s.get("glb"), "rig": s.get("glb"),
           "model_clean": s.get("model"), "pliki": {"glb": {"plik": glb.name, "mb": round(glb.stat().st_size / 2 ** 20, 1)}},
           "szkielet": {"kosci": s.get("kosci"), "korzen": s.get("korzen"), "bez_wag": s.get("bez_wag")},
           "przygotowanie": prz, "profile": profile,
           "ocena": None, **wspolne.pola_assetu(s), **dodatki}
    wspolne.zapisz_json(_katalog() / f"{ident}.json", rap)
    return rap


def wyniki() -> list[dict]:
    if wspolne.output() is None:
        return []
    _rejestruj_4w()
    r = []
    for j in sorted(_katalog().glob("*.json"), key=lambda p: p.stat().st_mtime):
        d = wspolne.czytaj_json(j)
        if not d.get("id"):
            continue
        k = Path(d["katalog"]) if d.get("katalog") else _katalog() / d["id"]
        d["katalog"] = str(k)
        d["podglad"] = str(k / "podglad.png")
        d["glb"] = str(k / d["pliki"]["glb"]["plik"]) if "glb" in d.get("pliki", {}) else None
        r.append(d)
    return r


def _obrazy(model_clean: str | None) -> tuple[str | None, str | None]:
    """Obrazy przodu i tyłu (z karty 1/2) dla modelu z karty 3 – przez raport 03 -> 02."""
    if not model_clean:
        return None, None
    c = wspolne.czytaj_json(Path(model_clean).parent.with_suffix(".json"))
    m = wspolne.czytaj_json(Path(c.get("zrodlo", "")).parent.with_suffix(".json")) if c.get("zrodlo") else {}
    przod = m.get("zrodlo")
    tyl = m.get("tyl")
    if not przod or not Path(przod).is_file():
        p = Path(c.get("zrodlo", "")).parent / "po_wycieciu.png"
        przod = str(p) if p.is_file() else None
    return przod, (tyl if tyl and Path(tyl).is_file() else None)


def _czy_czesci(przod: str | None, tyl: str | None) -> bool:
    """Postać – obraz z arkusza przód + tył (wybór „postać” w karcie 1, 01_qwen/widoki)."""
    return bool(przod and tyl and Path(przod).parent.name == "widoki" and Path(tyl).parent.name == "widoki")


def gotowe() -> list[dict]:
    """Do teksturowania: zaakceptowane szkielety (karta 4) i zaakceptowane modele bez szkieletu (karta 3), bez wyniku."""
    if wspolne.output() is None:
        return []
    zrobione = {d.get("model") for d in wyniki()}
    r = []
    rigi = {s.get("model"): s for s in szkielet.wyniki()}
    for s in szkielet.wyniki():
        if s.get("ocena") != "zaakceptowany" or not s.get("glb") or s["glb"] in zrobione:
            continue
        przod, tyl = _obrazy(s.get("model"))
        tryb = "caly"
        if _czy_czesci(przod, tyl) and s.get("manifest_id") in _wzrosty():
            tryb = "4widoki"
        r.append({"id": s["id"], "model": s["glb"], "rig": s["glb"], "model_clean": s.get("model"), "podglad": s.get("poza"),
                  "rodzaj": "szkielet", "tryb": tryb, "obraz_przod": przod, "obraz_tyl": tyl, **wspolne.pola_assetu(s)})
    for c in clean.wyniki():
        if c.get("ocena") != "zaakceptowany" or not c.get("glb") or c["glb"] in zrobione or c["glb"] in rigi:
            continue
        if wspolne.wartosc("szkielet", wspolne.pola_assetu(c), {}, "brak")[0] not in ("brak", None, ""):
            continue                                    # kategoria ze szkieletem – czeka na kartę 4
        przod, tyl = _obrazy(c["glb"])
        r.append({"id": c["id"], "model": c["glb"], "rig": None, "model_clean": c["glb"], "podglad": c.get("podglad"),
                  "rodzaj": "statyczny", "tryb": "caly", "obraz_przod": przod, "obraz_tyl": tyl, **wspolne.pola_assetu(c)})
    return r


def _uruchom(cmd, LOG, env=None) -> tuple[int, dict | None, str]:
    with open(LOG, "ab") as plik_logu:
        w = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=plik_logu, text=True, env=env or wspolne.env_narzedzi())
    linia = next((l for l in w.stdout.splitlines() if l.startswith("@@ ")), None)
    blad = next((l for l in reversed(w.stdout.splitlines()) if l.strip()), "")
    return w.returncode, (json.loads(linia[3:]) if linia else None), blad


def uruchom(elementy: list[dict], ustawienia: dict, log, postep) -> None:
    """elementy: jak z gotowe() [{id, model, rig?, model_clean, tryb, obraz_przod, obraz_tyl, kategoria?, ...}];
    ustawienia: gpu (lista kart), tex_czesc, tex_caly, formaty, wyostrz (bool)."""
    postacie = [e for e in elementy if e.get("tryb") == "4widoki"]
    elementy = [e for e in elementy if e.get("tryb") != "4widoki"]
    if postacie:
        uruchom_4w(postacie, log, postep)
    if not elementy:
        return
    kat = _katalog()
    kat.mkdir(parents=True, exist_ok=True)
    LOG = wspolne.log_plik("tekstury")
    karty = [int(k) for k in (ustawienia.get("gpu") or [0])]
    for karta in karty:
        obce = wspolne.obce_na_karcie(karta, wlasne=(TEKSTURUJ.name, "blender"))
        if obce:
            raise RuntimeError(f"{wspolne.KARTY_NAZWY.get(karta, karta)} zajęta: " + ", ".join(obce))
    tex_czesc = int(ustawienia.get("tex_czesc") or TEX_CZESC)
    tex_caly = int(ustawienia.get("tex_caly") or TEX_CALY)
    wyostrz = bool(ustawienia.get("wyostrz", True)) and wspolne.sc("python_comfyui").is_file()
    zajete = set()
    przygotowane = []                                  # (ident, element, [zadania], katalog części)
    for nr, e in enumerate(elementy, 1):
        ident = e.get("nadpisz")
        if not ident:
            baza = wspolne.slug(e.get("id") or Path(e["model"]).stem)
            ident, n = baza, 2
            while (kat / f"{ident}.json").exists() or ident in zajete:
                ident, n = f"{baza}_{n}", n + 1
        zajete.add(ident)
        if not e.get("obraz_przod") or not Path(e["obraz_przod"]).is_file():
            log(f"[{nr}/{len(elementy)}] BŁĄD: {ident}: brak obrazu przodu (arkusz z karty 1) – pomijam")
            continue
        C = kat / ident / "_czesci"
        if (kat / ident).exists():
            shutil.rmtree(kat / ident)
        C.mkdir(parents=True)
        zadania = []
        kod, _, blad = _uruchom([str(wspolne.sc("python_trellis")), "-I", str(WYCINKI), str(C), e["obraz_przod"], "--caly"], LOG)
        if kod != 0:
            log(f"[{nr}/{len(elementy)}] BŁĄD: {ident}: wycinek referencji: {blad}")
            continue
        zadania.append({"id": ident, "czesc": "caly", "mesh": e["model_clean"] or e["model"], "obraz": str(C / "caly_przod.png"),
                        "wyjscie": str(C / "caly_tex.glb"), "tex": tex_caly})
        if wyostrz:
            postep(nr, len(elementy), f"{ident} – RealESRGAN x4 na wycinkach", 2, 4)
            obrazy = [z["obraz"] for z in zadania]
            kod, w, blad = _uruchom([str(wspolne.sc("python_comfyui")), "-I", str(WYOSTRZ), str(ROZMIAR_WYCINKA)] + obrazy, LOG,
                                    env=wspolne.env_narzedzi(CUDA_VISIBLE_DEVICES=karty[0]))
            if kod != 0:
                log(f"[{nr}/{len(elementy)}] UWAGA: {ident}: wyostrzanie nie powiodło się ({blad}) – wycinki bez powiększenia")
        przygotowane.append((ident, e, zadania, C))
    if not przygotowane:
        return

    # ---------- teksturowanie: każda postać w całości na jednej karcie (karty nie czekają na siebie), model ładowany raz
    # na kartę; sklejenie postaci rusza od razu po jej częściach, w osobnym wątku (procesor) ----------
    podzial = wspolne.podziel_na_karty(przygotowane, karty)
    razem_zadan = sum(len(zs) for _, _, zs, _ in przygotowane)
    log(f"TRELLIS tekstury: {len(przygotowane)} model(i), {razem_zadan} części, na kartach {sorted(podzial)}, log: {LOG}")
    licznik = [0]
    gotowe_modele = [0]
    wyniki_cz = {}
    sklejacze = []

    def sklej(nr, ident, e, zadania, C):
        gotowe_cz = [z for z in zadania if (ident, z["czesc"]) in wyniki_cz]
        if len(gotowe_cz) != len(zadania):
            log(f"BŁĄD: {ident}: brak tekstur dla części: " + ", ".join(z["czesc"] for z in zadania if (ident, z["czesc"]) not in wyniki_cz))
            return
        postep(nr, len(przygotowane), f"{ident} – sklejanie, podgląd", 4, 4)
        wspolne_arg = ["--wyjscie", str(kat / ident), "--id", ident, "--format", *ustawienia.get("formaty", ["glb", "fbx"]),
                       "--polysk", str(clean.POLYSK_MAX), "--czesci", *[f"{z['czesc']}={z['wyjscie']}" for z in gotowe_cz]]
        cmd = [str(wspolne.BLENDER), "--background", "--factory-startup", "--python", str(SKLEJ), "--", *wspolne_arg]
        if e.get("rig"):
            cmd += ["--rig", e["rig"]]
        kod, raport, blad = _uruchom(cmd, LOG)
        if kod != 0 or not raport:
            log(f"BŁĄD: {ident}: sklejanie: {blad} (log: {LOG})")
            return
        for z in gotowe_cz if not ustawienia.get("zachowaj_czesci") else []:   # części po sklejeniu niepotrzebne (zostają wycinki)
            Path(z["wyjscie"]).unlink(missing_ok=True)
            if z["czesc"] != "caly":
                Path(z["mesh"]).unlink(missing_ok=True)
        raport.update(model=e["model"], model_clean=e.get("model_clean"), rig=e.get("rig"), rodzaj=e.get("rodzaj"), tryb=e.get("tryb"),
                      czasy_czesci={z["czesc"]: wyniki_cz[(ident, z["czesc"])]["czas_s"] for z in gotowe_cz},
                      karta=wyniki_cz[(ident, gotowe_cz[0]["czesc"])].get("karta"),
                      ocena=None, ustawienia={"gpu": karty, "tex_czesc": tex_czesc, "tex_caly": tex_caly, "wyostrz": wyostrz},
                      **wspolne.pola_assetu(e))
        wspolne.zapisz_json(kat / f"{ident}.json", raport)
        gotowe_modele[0] += 1
        szk = raport.get("szkielet")
        log(f"[{gotowe_modele[0]}/{len(przygotowane)}] gotowe: {ident} – {len(gotowe_cz)} część(i), {raport['trojkaty']} trójkątów, "
            f"tekstury {sum(raport['czasy_czesci'].values()):.0f} s, sklejenie {raport['czas_s']} s"
            + (f", szkielet {szk['kosci']} kości (korzeń {szk['korzen']}, bez wag {szk['bez_wag']})" if isinstance(szk, dict) else ""))

    def partia(karta, lista):
        nazwa_k = wspolne.KARTY_NAZWY.get(karta, f"GPU {karta}")
        zadania_k = [z for _, _, zs, _ in lista for z in zs]
        plik = kat / f".zadania_gpu{karta}.json"
        plik.write_text(json.dumps({"zadania": zadania_k}, ensure_ascii=False))
        oczekuja = {ident: (nr, e, zs, C) for nr, (ident, e, zs, C) in enumerate(lista, 1)}
        pozostale = {ident: {z["czesc"] for z in zs} for ident, (_, _, zs, _) in oczekuja.items()}
        with open(LOG, "ab") as plik_logu:
            proces = subprocess.Popen([str(wspolne.sc("python_trellis")), "-u", str(TEKSTURUJ), str(plik)], stdout=subprocess.PIPE, stderr=plik_logu,
                                      text=True, bufsize=1, start_new_session=True, env=wspolne.env_narzedzi(CUDA_VISIBLE_DEVICES=karta))
            for linia in proces.stdout:
                if not linia.startswith("@@ "):
                    continue
                d = json.loads(linia[3:])
                if "gotowe" in d:
                    licznik[0] += 1
                    d["karta"] = karta
                    wyniki_cz[(d["gotowe"], d["czesc"])] = d
                    log(f"[{licznik[0]}/{razem_zadan}] tekstura: {d['gotowe']} / {d['czesc']} – {d['czas_s']} s, VRAM {d['vram_gb']} GB [{nazwa_k}]")
                    postep(licznik[0], razem_zadan, f"{d['gotowe']} / {d['czesc']} [{nazwa_k}]", 3, 4)
                    pozostale[d["gotowe"]].discard(d["czesc"])
                elif "blad" in d:
                    log(f"BŁĄD tekstury [{nazwa_k}]: {d.get('id')} / {d.get('czesc')}: {d['blad']}")
                    pozostale[d["id"]].discard(d["czesc"])
                elif d.get("etap") and not d.get("id"):
                    log(f"[{nazwa_k}] {d['etap']}" + (f" ({d['czas_s']} s)" if d.get("czas_s") else ""))
                for ident in [i for i, r in pozostale.items() if not r]:    # wszystkie części postaci gotowe -> sklejanie od razu
                    del pozostale[ident]
                    nr, e, zs, C = oczekuja[ident]
                    w = threading.Thread(target=sklej, args=(nr, ident, e, zs, C), daemon=True)
                    w.start()
                    sklejacze.append(w)
            proces.wait()
        plik.unlink(missing_ok=True)
        for ident in list(pozostale):                       # proces padł w trakcie – reszta bez tekstur
            log(f"BŁĄD [{nazwa_k}]: {ident}: brak tekstur części {sorted(pozostale[ident])}")

    watki = [threading.Thread(target=partia, args=(k, lista), daemon=True) for k, lista in podzial.items()]
    for w in watki:
        w.start()
    for w in watki:
        w.join()
    for w in sklejacze:
        w.join()


# ---------- postacie: tekstura z 4 widoków (Qwen profile na 3090 + 3080, teksturowanie bez okna na 3060 + CPU) ----------
def uruchom_4w(elementy: list[dict], log, postep) -> None:
    """elementy: postacie z gotowe() z tryb == "4widoki" (szkielet z karty 4, manifest_id z tabeli wzrostów).
    Paczki po PACZKA_4W: tor 1 robi profile paczki n + 1, a tor 2 w tym czasie teksturuje paczkę n."""
    LOG = wspolne.log_plik("tekstury")
    blendery = [f"{wspolne.KARTY_NAZWY.get(k['index'], k['index'])}: {p['nazwa']}" for k in wspolne.karty() if k["index"] in KARTY_QWEN
                for p in k["procesy"] if p["nazwa"] == "blender"]
    if blendery:                                   # okno Blendera na karcie z ekranami zabiera Qwenowi pamięć (brak pamięci w połowie partii)
        raise RuntimeError("Wyłącz Blendera z oknem przed teksturowaniem postaci (" + ", ".join(blendery) + ")")
    for karta in (*KARTY_QWEN, KARTA_TLA):
        obce = wspolne.obce_na_karcie(karta, wlasne=("qwen21_usluga.py",))
        if obce:
            raise RuntimeError(f"{wspolne.KARTY_NAZWY.get(karta, karta)} zajęta: " + ", ".join(obce))
    rigi = {s["id"]: s for s in szkielet.wyniki()}
    lista = []
    for e in elementy:
        s, mid = rigi.get(e["id"]), e.get("manifest_id")
        if not s or mid not in _wzrosty():
            log(f"BŁĄD: {e['id']}: brak szkieletu albo wzrostu w configs/wzrost_postaci.json – pomijam")
            continue
        wzrost = Path(s["glb"]).with_name(f"{s['id']}_wzrost.glb")      # bryła ze szkieletem we właściwym wzroście (wzorce, rzut)
        if not wzrost.exists():
            with open(LOG, "ab") as plik_logu:          # skaluj_postac.py: „@@ …” to tekst, nie JSON – bez _uruchom
                w = subprocess.run([str(wspolne.BLENDER), "-b", "--factory-startup", "--python", str(SKALUJ), "--", "--wejscie",
                                    s["glb"], "--wyjscie", str(wzrost), "--wzrost", str(_wzrosty()[mid])], stdout=plik_logu, stderr=plik_logu)
            if w.returncode != 0 or not wzrost.exists():
                log(f"BŁĄD: {e['id']}: skalowanie do wzrostu {_wzrosty()[mid]} m (log: {LOG})")
                continue
        lista.append((e["id"], mid, s))
    if not lista:
        return
    paczki = [lista[i:i + PACZKA_4W] for i in range(0, len(lista), PACZKA_4W)]
    log(f"Tekstury z 4 widoków: {len(lista)} postaci w {len(paczki)} paczkach, log: {LOG}")
    for ident, _, _ in lista:                                         # „powtórz” – nowe profile i tekstura od zera
        K = _katalog_4w(ident)
        if (_katalog() / f"{ident}.json").exists():
            (_katalog() / f"{ident}.json").unlink()
            for p in list(K.glob("*")) + list((K / "qwen_boki").glob("profil_*")):
                if p.is_file() and not p.name.startswith("wzorzec_"):
                    p.unlink()
    gotowe_paczki = []                                                # paczki z profilami – kolejka toru 2
    koniec = threading.Event()
    licznik = [0]

    def tor_2():
        while not (koniec.is_set() and not gotowe_paczki):
            if not gotowe_paczki:
                time.sleep(5)
                continue
            for ident, mid, s in gotowe_paczki.pop(0):
                t0 = time.monotonic()
                licznik[0] += 1
                nr = licznik[0]
                postep(nr, len(lista), f"{mid} – przygotowanie obrazów, tekstura (Blender bez okna)", 2, 2)
                kod, prz, blad = _uruchom([str(wspolne.sc("python_trellis")), str(TU_4W / "przygotuj_postac.py"), ident], LOG)
                if kod != 0:
                    log(f"[{nr}/{len(lista)}] BŁĄD: {mid}: przygotowanie obrazów: {blad}")
                    continue
                kod, tx, blad = _uruchom([str(wspolne.BLENDER), "-b", "--factory-startup", "--python", str(TU_4W / "tekstura_tlo.py"),
                                          "--", ident], LOG, env=wspolne.env_narzedzi(CUDA_VISIBLE_DEVICES=KARTA_TLA))
                if kod != 0 or not tx:
                    log(f"[{nr}/{len(lista)}] BŁĄD: {mid}: tekstura: {blad}")
                    continue
                K = _katalog_4w(ident)
                kod, pg, blad = _uruchom([str(wspolne.BLENDER), "-b", "--factory-startup", "--python", str(PODGLAD_4W), "--",
                                          "--wejscie", str(K / f"{ident}_tekstura.glb"), "--wyjscie", str(K / "podglad.png")], LOG,
                                         env=wspolne.env_narzedzi(CUDA_VISIBLE_DEVICES=KARTA_TLA))
                _raport_4w(ident, s, {"trojkaty": (pg or {}).get("trojkaty"), "wzrost_m": tx.get("wzrost"), "pokrycie": tx.get("pokrycie"),
                                      "czas_s": round(time.monotonic() - t0, 1)})
                log(f"[{nr}/{len(lista)}] gotowe: {mid} ({ident}) – wzrost {tx.get('wzrost')} m, {round(time.monotonic() - t0)} s")

    watek = threading.Thread(target=tor_2, daemon=True)
    watek.start()
    try:
        for n, paczka in enumerate(paczki, 1):                        # tor 1: profile Qwena, paczka po paczce
            postep(n, len(paczki), f"paczka {n}/{len(paczki)} – profile z boku (Qwen, 3090 + 3080)", 1, 2)
            log(f"=== paczka {n}/{len(paczki)}: " + " ".join(m for _, m, _ in paczka) + " ===")
            with open(LOG, "ab") as plik_logu:
                proces = subprocess.Popen([str(wspolne.sc("python_trellis")), "-u", str(TU_4W / "profile_partia.py"), *[m for _, m, _ in paczka]],
                                          stdout=subprocess.PIPE, stderr=plik_logu, text=True, bufsize=1, env=wspolne.env_narzedzi())
                for linia in proces.stdout:
                    log(f"   {linia.rstrip()}")
                proces.wait()
            if proces.returncode != 0:
                log(f"BŁĄD: paczka {n}: profile zakończone kodem {proces.returncode} (log: {LOG})")
            gotowe_paczki.append(paczka)
    finally:
        koniec.set()
        watek.join()
    log(f"Tekstury z 4 widoków: koniec – {len(lista)} postaci; przed eksportem obejrzyj je w Blenderze (po zatrzymaniu Qwena)")
