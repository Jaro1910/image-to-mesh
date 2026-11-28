"""Karta 5 – Animacja. A: ruchy z opisu (Kimodo, RTX 3080) -> biblioteka ruchów; B: nałożenie ruchów na postacie.

Wyniki: <output>/06_animacja/ruchy/<nazwa>.bvh + <nazwa>.json     biblioteka (wspólna dla wszystkich postaci ludzkich)
        <output>/06_animacja/<postać>/<postać>.glb (.fbx), podglad_ruchow.blend, raport.json
        <output>/06_animacja/<postać>.json                         klipy + ocena każdego klipu
"""
import json
import os
import random
import shutil
import subprocess
import time
from pathlib import Path

from . import qwen, szkielet, wspolne

CODE = wspolne.CODE
KIMODO = CODE / "envs/kimodo/bin/kimodo_gen"
MODEL = "Kimodo-SOMA-RP-v1.1"
SKRYPT = CODE / "scripts/blender/animuj_kimodo.py"
POKAZ = CODE / "scripts/blender/pokaz_ruch.py"
ODTWORZ = CODE / "scripts/blender/odtworz.py"
PRESETY = Path(__file__).resolve().parent.parent / "ruchy_domyslne.json"      # lista startowa (dostarczona)
LISTA = Path(__file__).resolve().parent.parent / "ruchy_lista.json"           # lista usera – ustawienia programu
KARTA = 0                                           # RTX 3090 (cuda:0) – zasada usera


def _kat() -> Path:
    return wspolne.output() / "06_animacja"


def presety() -> list[dict]:
    """Lista ruchów i serii do zaznaczania; przy pierwszym użyciu = lista dostarczona."""
    return json.loads((LISTA if LISTA.exists() else PRESETY).read_text())


def _zapisz_liste(lista: list[dict]) -> None:
    LISTA.write_text("[\n" + ",\n".join("  " + json.dumps(p, ensure_ascii=False) for p in lista) + "\n]\n")


def dodaj_do_listy(nazwa: str, kroki: list[dict]) -> list[dict]:
    """Nowy ruch (1 krok) albo seria (2+ kroki); nazwa już zajęta dostaje _2, _3…"""
    kroki = [{"prompt": k["prompt"].strip(), "sekundy": float(k.get("sekundy") or 3)} for k in kroki if k.get("prompt", "").strip()]
    if not kroki:
        raise ValueError("brak opisu ruchu")
    lista = presety()
    zajete = {p["nazwa"] for p in lista}
    baza = wspolne.slug(nazwa or ("seria" if len(kroki) > 1 else "ruch_wlasny"))
    ident, n = baza, 2
    while ident in zajete:
        ident, n = f"{baza}_{n}", n + 1
    lista.append({"nazwa": ident, "kroki": kroki})
    _zapisz_liste(lista)
    return lista


def usun_z_listy(nazwa: str) -> list[dict]:
    lista = [p for p in presety() if p["nazwa"] != nazwa]
    _zapisz_liste(lista)
    return lista


def ruchy() -> list[dict]:
    if wspolne.output() is None:
        return []
    r = []
    for j in sorted((_kat() / "ruchy").glob("*.json"), key=lambda p: p.stat().st_mtime):
        d = wspolne.czytaj_json(j)
        if d.get("id"):
            d["bvh"] = str(_kat() / "ruchy" / f"{d['id']}.bvh")
            r.append(d)
    return r


def _sprawdz_karte(log) -> None:
    qwen.USLUGA.zatrzymaj(log)                       # usługa Qwen zajmuje 3090 (i 3080)
    obce = wspolne.obce_na_karcie(KARTA)
    if obce:
        raise RuntimeError("RTX 3090 zajęta: " + ", ".join(obce))


def generuj(zadania: list[dict], ustawienia: dict, log, postep) -> None:
    """zadania: [{nazwa, kroki: [{prompt, sekundy}]}] – jeden krok = zwykły ruch, kilka = sekwencja z przejściami.
    ustawienia: seed, warianty, kroki_dyfuzji."""
    _sprawdz_karte(log)
    kat = _kat() / "ruchy"
    tmp = kat / ".tmp"
    LOG = wspolne.log_plik("animacja")
    env = wspolne.env_narzedzi(HF_HOME=str(wspolne.sc("hf_cache")), HF_HUB_OFFLINE=1,
                               HF_TOKEN_PATH=Path.home() / ".cache/huggingface/token",
                               CUDA_VISIBLE_DEVICES=KARTA, TEXT_ENCODER_DEVICE="cpu")
    warianty = max(1, int(ustawienia.get("warianty", 1)))
    for nr, z in enumerate(zadania, 1):
        kroki = [k for k in z["kroki"] if k.get("prompt", "").strip()]
        if not kroki:
            continue
        baza = wspolne.slug(z.get("nazwa") or "ruch")
        prompt = " ".join(k["prompt"].strip().rstrip(".") + "." for k in kroki)
        sekundy = [float(k.get("sekundy") or 4) for k in kroki]
        seed = ustawienia.get("seed")
        seed = random.randint(0, 2**31 - 1) if seed is None else int(seed)
        postep(nr, len(zadania), f"{baza} – Kimodo", 0, 1)
        shutil.rmtree(tmp, ignore_errors=True)
        tmp.mkdir(parents=True)
        cmd = [str(KIMODO), prompt, "--model", MODEL, "--duration", " ".join(f"{s:g}" for s in sekundy),
               "--num_samples", str(warianty), "--diffusion_steps", str(int(ustawienia.get("kroki_dyfuzji", 100))),
               "--seed", str(seed), "--bvh", "--output", str(tmp / baza)]
        start = time.monotonic()
        with open(LOG, "ab") as plik_logu:
            w = subprocess.run(cmd, cwd=tmp, env=env, stdout=plik_logu, stderr=subprocess.STDOUT)
        pliki = sorted(tmp.rglob("*.bvh"))
        if w.returncode != 0 or not pliki:
            log(f"[{nr}/{len(zadania)}] BŁĄD: {baza}: Kimodo zakończył się kodem {w.returncode} (log: {LOG})")
            continue
        for i, bvh in enumerate(pliki, 1):
            ident = wspolne.wolne_id(kat, baza if len(pliki) == 1 else f"{baza}_w{i}")
            shutil.move(str(bvh), kat / f"{ident}.bvh")
            klatki = next((int(l.split()[1]) for l in (kat / f"{ident}.bvh").read_text().splitlines()
                           if l.startswith("Frames:")), None)
            wspolne.zapisz_json(kat / f"{ident}.json", {
                "id": ident, "kroki": kroki, "prompt": prompt, "sekundy": sekundy, "seed": seed, "wariant": i,
                "klatki": klatki, "kroki_dyfuzji": int(ustawienia.get("kroki_dyfuzji", 100)), "model": MODEL,
                "czas_s": round(time.monotonic() - start, 1), "utworzono": time.strftime("%Y-%m-%d %H:%M:%S"),
                "ocena": None})
            log(f"[{nr}/{len(zadania)}] gotowe: {ident} – {sum(sekundy):g} s, {klatki} klatek")
        shutil.rmtree(tmp, ignore_errors=True)


def postacie() -> list[dict]:
    """Zaakceptowane, oteksturowane postacie ze szkieletem z karty 5 (ludzie z nazwami Kimodo – do animacji);
    szkielety z karty 4 bez tekstur – informacyjnie (czekają na kartę 5)."""
    from . import tekstury
    r = []
    rigi = {s["glb"]: s for s in szkielet.wyniki() if s.get("glb")}
    z_tekstur = set()
    for t in tekstury.wyniki():
        if t.get("ocena") != "zaakceptowany" or not t.get("glb") or not t.get("rig"):
            continue
        s = rigi.get(t["rig"], {})
        z_tekstur.add(t["rig"])
        ok = s.get("typ") == "czlowiek" and bool(s.get("mapowanie_kosci")) and isinstance(t.get("szkielet"), dict)
        r.append({"id": t["id"], "model": t["glb"], "podglad": t["podglad"], "typ": s.get("typ"), "animowalna": ok,
                  "powod": "" if ok else ("Kimodo animuje tylko ludzi" if s.get("typ") != "czlowiek" else "kości nienazwane lub szkielet nieprzypięty")})
    for s in szkielet.wyniki():
        if s.get("ocena") == "zaakceptowany" and s.get("glb") and s["glb"] not in z_tekstur and s.get("typ") == "czlowiek":
            # proces ★: tekstura -> sklejenie (03_clean/<id>/sklejona.json) -> szkielet; szkielet musi być młodszy od sklejenia
            znacznik = Path(s.get("model") or "").parent / "sklejona.json"
            z_tekstury = znacznik.exists() and Path(s["glb"]).exists() and Path(s["glb"]).stat().st_mtime > znacznik.stat().st_mtime
            ok = z_tekstury and bool(s.get("mapowanie_kosci"))
            tekstura = any((wspolne.output() / "zatwierdzone" / n / f"{n}_tekstura.glb").exists() for n in {s["id"], s.get("manifest_id") or s["id"]})
            powod = ("" if ok else "kości nienazwane" if z_tekstury else
                     "szkielet zrobiony przed teksturą – karta 5: sklej z tekstury i szkielet od nowa" if tekstura else
                     "bez tekstur – najpierw karta 4")
            r.append({"id": s["id"], "model": s["glb"], "podglad": s["poza"], "typ": s.get("typ"), "animowalna": ok, "powod": powod})
    return r


def wyniki() -> list[dict]:
    if wspolne.output() is None:
        return []
    r = []
    for j in sorted(_kat().glob("*.json"), key=lambda p: p.stat().st_mtime):
        d = wspolne.czytaj_json(j)
        if d.get("id") and d.get("klipy") is not None:
            d["katalog"] = str(_kat() / d["id"])
            d["blend"] = str(_kat() / d["id"] / "podglad_ruchow.blend")
            r.append(d)
    return r


def naloz(postacie_: list[dict], nazwy_ruchow: list[str], ustawienia: dict, log, postep, oceny: dict | None = None) -> None:
    """postacie_: [{model, id?}] (modele ze szkieletem), nazwy_ruchow: id z biblioteki; ustawienia: fbx, w_miejscu."""
    kat = _kat()
    bvh = [str(kat / "ruchy" / f"{n}.bvh") for n in nazwy_ruchow if (kat / "ruchy" / f"{n}.bvh").exists()]
    if not bvh:
        raise RuntimeError("nie wybrano ruchów z biblioteki")
    LOG = wspolne.log_plik("animacja")
    for nr, p in enumerate(postacie_, 1):
        ident = wspolne.slug(p.get("id") or Path(p["model"]).stem)
        postep(nr, len(postacie_), f"{ident} – {len(bvh)} ruchów", 0, 1)
        cmd = [str(wspolne.BLENDER), "--background", "--factory-startup", "--python", str(SKRYPT), "--",
               "--model", p["model"], "--wyjscie", str(kat / ident), "--id", ident, *bvh]
        if ustawienia.get("fbx", True):
            cmd.insert(cmd.index("--model"), "--fbx")
        if ustawienia.get("w_miejscu"):
            cmd.insert(cmd.index("--model"), "--w_miejscu")
        with open(LOG, "ab") as plik_logu:
            w = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=plik_logu, text=True, env=wspolne.env_narzedzi())
        linia = next((l for l in w.stdout.splitlines() if l.startswith("@@ ")), None)
        if w.returncode != 0 or linia is None:
            blad = next((l for l in reversed(w.stdout.splitlines()) if l.strip()), "")
            log(f"[{nr}/{len(postacie_)}] BŁĄD: {ident}: {blad or 'Blender kod ' + str(w.returncode)} (log: {LOG})")
            continue
        raport = json.loads(linia[3:])
        wspolne.zapisz_json(kat / f"{ident}.json", {
            "id": ident, "model": p["model"], "pliki": raport.get("pliki", {}), "w_miejscu": raport.get("w_miejscu"),
            "klipy": [{**k, "ocena": (oceny or {}).get(k["nazwa"])} for k in raport["ruchy"]],
            "utworzono": time.strftime("%Y-%m-%d %H:%M:%S")})
        log(f"[{nr}/{len(postacie_)}] gotowe: {ident} – {len(raport['ruchy'])} klipów")


def usun_klip(postac: str, klip: str, log, postep) -> None:
    """Odrzucony klip znika z pliku postaci: przebudowa GLB/FBX z pozostałymi klipami (oceny zostają).
    Gdy nie zostaje żaden klip – usuwany jest cały wynik postaci."""
    d = wspolne.czytaj_json(_kat() / f"{postac}.json")
    zostaja = [k for k in d.get("klipy", []) if k["nazwa"] != klip]
    if not zostaja:
        wspolne.usun_wynik("06_animacja", postac)
        log(f"usunięto {postac} – nie zostały żadne klipy")
        return
    brak = [k["nazwa"] for k in zostaja if not (_kat() / "ruchy" / f"{k['nazwa']}.bvh").exists()]
    if brak:
        raise RuntimeError(f"nie mogę przebudować {postac}: brak w bibliotece ruchów: {', '.join(brak)}")
    naloz([{"model": d["model"], "id": postac}], [k["nazwa"] for k in zostaja],
          {"fbx": "fbx" in d.get("pliki", {}), "w_miejscu": d.get("w_miejscu")}, log, postep,
          oceny={k["nazwa"]: k.get("ocena") for k in zostaja})
    log(f"usunięto klip {klip} z {postac}")


def ocen_klip(postac: str, klip: str, ocena: str | None) -> dict:
    j = _kat() / f"{postac}.json"
    d = wspolne.czytaj_json(j)
    for k in d.get("klipy", []):
        if k["nazwa"] == klip:
            k["ocena"] = ocena
    wspolne.zapisz_json(j, d)
    return d


def pokaz_ruch(bvh: str) -> None:
    """Szkielet Kimodo w ruchu; scena w ruchy/.podglad/<nazwa>.blend."""
    wspolne.podglad_blender([bvh], Path(bvh).parent / ".podglad" / (Path(bvh).stem + ".blend"))


def pokaz_postac(blend: str) -> None:
    wspolne.blender_okno(blend, "--python", str(ODTWORZ))
