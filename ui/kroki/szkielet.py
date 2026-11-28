"""Karta 4 – Szkielet: oczyszczony model -> szkielet i wagi (SkinTokens, RTX 3080) + nazwy kości + poza testowa.

Wyniki: <output>/04_szkielet/<id>/<id>.glb, <id>.fbx, poza.png, raport.json
        <output>/04_szkielet/<id>.json   raport + ocena (dla UI)
Kości dostają automatycznie nazwy (scripts/blender/nazwy_kosci.py): ludzie – Kimodo (SOMA), zwierzęta – czworonóg
(Hips, Spine, Neck, Head, Tail, FrontLeg/RearLeg .L/.R), ptaki w locie (Wing*, Leg*, Tail*), ryby (Spine*, Fin*)
+ uwagi o wadach szkieletu; na końcu kość Root w (0,0,0) nad Hips (Unreal).
Typ szkieletu: wybór przy modelu > manifest (pole `szkielet`) > preset kategorii (ui/presety.json) > „inny”.
"""
import json
import os
import subprocess
import threading
import time
from pathlib import Path

from . import clean, qwen, wspolne

CODE = wspolne.CODE
SKRYPT = CODE / "scripts/blender/szkielet_przygotuj.py"
POKAZ = CODE / "scripts/blender/pokaz_ruch.py"
TYPY = {"człowiek": "czlowiek", "zwierzę": "zwierze", "ptak": "ptak", "owad": "owad", "pająk": "pajak", "pajak": "pajak", "ryba": "ryba", "inny obiekt": "inny", "brak": "inny"}
KARTA = 0                                           # RTX 3090 (cuda:0) – zasada usera


def _katalog() -> Path:
    return wspolne.output() / "04_szkielet"


def wyniki() -> list[dict]:
    if wspolne.output() is None:
        return []
    r = []
    for j in sorted(_katalog().glob("*.json"), key=lambda p: p.stat().st_mtime):
        d = wspolne.czytaj_json(j)
        if not d.get("id"):
            continue
        k = _katalog() / d["id"]
        d["katalog"] = str(k)
        d["poza"] = str(k / "poza.png")
        d["glb"] = str(k / d["pliki"]["glb"]["plik"]) if "glb" in d.get("pliki", {}) else None
        d["proces"] = wspolne.czytaj_json(k / "proces.json")       # kontrola / wagi / test ruchu (proces 3.11.2026)
        r.append(d)
    return r


def z_tekstury(model: str | Path) -> bool:
    """Bryła w 03_clean sklejona z zatwierdzonej tekstury (znacznik sklejona.json nie starszy od tekstury)."""
    z = Path(model).parent / "sklejona.json"
    t = Path(wspolne.czytaj_json(z).get("tekstura", "")) if z.exists() else None
    return bool(t and t.is_file() and z.stat().st_mtime >= t.stat().st_mtime)


def _tekstura_postaci(*nazwy) -> bool:
    return any((wspolne.output() / "zatwierdzone" / n / f"{n}_tekstura.glb").exists() for n in nazwy if n)


def gotowe_z_3() -> list[dict]:
    """Zaakceptowane modele z karty 3, jeszcze bez szkieletu. Postać z teksturą, a bryła niesklejona z niej – ostrzeżenie."""
    zrobione = {d.get("model") for d in wyniki()}
    r = []
    for c in clean.wyniki():
        if c.get("ocena") != "zaakceptowany" or not c.get("glb") or c["glb"] in zrobione:
            continue
        typ = wspolne.wartosc("szkielet", wspolne.pola_assetu(c), {}, None)[0]
        uwaga = ""
        if not z_tekstury(c["glb"]):
            if _tekstura_postaci(c["id"], c.get("manifest_id")):
                uwaga = "goła bryła – postać ma teksturę: użyj „Sklej” w sekcji ★"
            elif typ in (None, "czlowiek"):
                uwaga = "bez tekstury – postać najpierw w karcie 4. Tekstury"
        r.append({"id": c["id"], "model": c["glb"], "podglad": c["podglad"], **wspolne.pola_assetu(c), "typ_domyslny": typ, "uwaga": uwaga})
    return r


def uruchom(elementy: list[dict], ustawienia: dict, log, postep) -> None:
    """elementy: [{model, id?, typ ('auto' = wg manifestu/presetu), kategoria?, manifest_id?, manifest?}],
    ustawienia: transfer, formaty, top_k, top_p, temperature, num_beams, gpu (lista kart; elementy dzielone po równo,
    każda karta liczy swoje równolegle; jeden proces SkinTokens na listę, model ładowany raz)."""
    karty = [int(k) for k in (ustawienia.get("gpu") or [KARTA])]
    qwen.USLUGA.zatrzymaj(log)                       # usługa Qwen zajmuje 3090 (i 3080)
    for karta in karty:
        obce = wspolne.obce_na_karcie(karta, wlasne=("demo.py",))
        if obce:
            raise RuntimeError(f"{wspolne.KARTY_NAZWY.get(karta, karta)} zajęta: " + ", ".join(obce))
    kat = _katalog()
    LOG = wspolne.log_plik("szkielet")
    zajete = set()
    praca = []                                       # (nr, element, ident) – identyfikatory nadane z góry, przed równoległością
    for nr, e in enumerate(elementy, 1):
        ident = e.get("nadpisz")
        if not ident:
            baza = wspolne.slug(e.get("id") or Path(e["model"]).stem)
            ident, n = baza, 2
            while (kat / f"{ident}.json").exists() or ident in zajete:
                ident, n = f"{baza}_{n}", n + 1
        zajete.add(ident)
        praca.append((nr, e, ident))
    podzial = wspolne.podziel_na_karty(praca, karty)
    log(f"SkinTokens: {len(praca)} model(i) na kartach {sorted(podzial)}")
    bledy = []

    def po_skintokens(karta, nr, e, ident):
        nazwa_k = wspolne.KARTY_NAZWY.get(karta, f"GPU {karta}")
        typ_e = e.get("typ")
        typ_e = None if typ_e in (None, "", "auto", "wg kategorii") else TYPY.get(typ_e, typ_e)
        typ, typ_skad = wspolne.wartosc("szkielet", {**e, "typ": typ_e}, {}, "inny", przy_modelu="typ")
        typ = TYPY.get(typ, typ)
        if typ not in ("czlowiek", "zwierze", "ptak", "owad", "pajak", "ryba", "inny"):
            log(f"[{nr}/{len(elementy)}] nieznany typ szkieletu {typ!r} ({typ_skad}) – przyjmuję „inny”")
            typ = "inny"
        cel = kat / ident
        surowy = cel / "_skintokens.glb"
        postep(nr, len(elementy), f"{ident} – nazwy kości i poza testowa", 2, 2)
        cmd = [str(wspolne.BLENDER), "--background", "--factory-startup", "--python", str(SKRYPT), "--",
               "--wejscie", str(surowy), "--wyjscie", str(cel), "--id", ident, "--typ", typ,
               "--format", *ustawienia.get("formaty", ["glb", "fbx"])]
        with open(LOG, "ab") as plik_logu:
            w = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=plik_logu, text=True, env=wspolne.env_narzedzi())
        surowy.unlink(missing_ok=True)
        linia = next((l for l in w.stdout.splitlines() if l.startswith("@@ ")), None)
        if w.returncode != 0 or linia is None:
            blad = next((l for l in reversed(w.stdout.splitlines()) if l.strip()), "")
            log(f"[{nr}/{len(elementy)}] BŁĄD: {ident}: {blad or 'Blender kod ' + str(w.returncode)} (log: {LOG})")
            bledy.append(ident)
            return
        raport = json.loads(linia[3:])
        raport.update(model=e["model"], ocena=None, ustawienia=ustawienia, typ_skad=typ_skad, karta=karta, **wspolne.pola_assetu(e))
        wspolne.zapisz_json(kat / f"{ident}.json", raport)
        log(f"[{nr}/{len(elementy)}] gotowe: {ident} – typ {typ} ({typ_skad}), {raport['kosci']} kości, nazwy: {raport['nazwy']}, "
            f"Root: {'tak' if raport.get('root_dodany') else 'nie'}, bez wag: {raport['bez_wag']}, maks. wpływów: {raport['max_wplywow']} [{nazwa_k}]"
            + (f" | UWAGI: {'; '.join(raport['uwagi'])}" if raport.get("uwagi") else ""))

    def tor(karta, lista):
        """Jeden proces SkinTokens na całą listę (model ładowany raz); świeży proces tylko po błędzie CUDA."""
        nazwa_k = wspolne.KARTY_NAZWY.get(karta, f"GPU {karta}")
        reszta = list(lista)
        while reszta:
            pozycje = []
            for nr, e, ident in reszta:
                (kat / ident).mkdir(parents=True, exist_ok=True)
                pozycje.append({"wejscie": e["model"], "wyjscie": str(kat / ident / "_skintokens.glb"),
                                "temperature": float(e.get("temperature", ustawienia.get("temperature", 1.0)))})
            plik = kat / f".lista_{os.getpid()}_{karta}.json"
            plik.write_text(json.dumps(pozycje, ensure_ascii=False))
            cmd = [str(wspolne.sc("repo_skintokens") / ".venv/bin/python"), "demo.py", "--lista", str(plik),
                   "--top_k", str(int(ustawienia.get("top_k", 5))), "--top_p", str(float(ustawienia.get("top_p", 0.95))),
                   "--temperature", str(float(ustawienia.get("temperature", 1.0))),
                   "--num_beams", str(int(ustawienia.get("num_beams", 10)))]
            if ustawienia.get("transfer", True):
                cmd.append("--use_transfer")
            porty = ustawienia.get("porty")                 # kilka instancji naraz = różne porty (SKINTOKENS_PORT/BPY_PORT)
            env = wspolne.env_narzedzi(HF_HUB_OFFLINE=1, CUDA_VISIBLE_DEVICES=karta,
                                       **({"SKINTOKENS_PORT": str(porty[0]), "SKINTOKENS_BPY_PORT": str(porty[1])} if porty else {}))
            po_wyjsciu = {str(kat / ident / "_skintokens.glb"): (nr, e, ident) for nr, e, ident in reszta}
            with open(LOG, "ab") as plik_logu:
                w = subprocess.Popen(cmd, cwd=wspolne.sc("repo_skintokens"), env=env, stdout=subprocess.PIPE, stderr=plik_logu, text=True, bufsize=1)
                for linia in w.stdout:
                    plik_logu.write(linia.encode())
                    plik_logu.flush()
                    if linia.startswith("@@ "):
                        _, wynik, wyjscie, *opis = linia.split(maxsplit=3)
                        nr, e, ident = po_wyjsciu.pop(wyjscie)
                        reszta = [r for r in reszta if r[2] != ident]
                        if wynik == "OK":
                            po_skintokens(karta, nr, e, ident)
                        else:
                            log(f"[{nr}/{len(elementy)}] BŁĄD: {ident}: SkinTokens {' '.join(opis).strip()} [{nazwa_k}] (log: {LOG})")
                            bledy.append(ident)
                w.wait()
            plik.unlink(missing_ok=True)
            if w.returncode != 75:
                for nr, e, ident in reszta:
                    log(f"[{nr}/{len(elementy)}] BŁĄD: {ident}: SkinTokens zakończył się kodem {w.returncode} [{nazwa_k}] (log: {LOG})")
                    bledy.append(ident)
                reszta = []
            elif reszta:
                log(f"błąd CUDA [{nazwa_k}] – świeży proces dla {len(reszta)} pozostałych")

    watki = [threading.Thread(target=tor, args=(k, lista), daemon=True) for k, lista in podzial.items()]
    for w in watki:
        w.start()
    for w in watki:
        w.join()
    if bledy:
        log(f"szkielet: nie udało się dla {len(bledy)}: {', '.join(bledy)}")


def pokaz(glb: str) -> None:
    """Blender: postać buja wszystkimi gałęziami szkieletu. Scena zapisana obok wyniku jako podglad.blend."""
    wspolne.podglad_blender([glb], Path(glb).parent / "podglad.blend")


# ---------- proces 3.11.2026: postacie zatwierdzone -> sklejenie -> SkinTokens (instancje) -> nazwy -> kontrola -> wagi -> ruch ----------
PROCES = CODE / "scripts/proces"


def postacie_zatwierdzone() -> list[dict]:
    """Postacie z zatwierdzone/<ID>/<ID>_tekstura.glb (karta tekstur) – wejście sklejenia."""
    z = wspolne.output() / "zatwierdzone"
    if not z.exists():
        return []
    sz = {d["id"]: d for d in wyniki() if d.get("glb")}
    r = []
    for p in sorted(z.iterdir()):
        if not (p / f"{p.name}_tekstura.glb").exists():
            continue
        s = wspolne.slug(p.name); bryla = wspolne.output() / "03_clean" / s / f"{s}.glb"
        sklejona = z_tekstury(bryla)
        d = sz.get(s)
        szkielet = ("" if not d or not Path(d["glb"]).exists() else
                    "z tekstury" if sklejona and Path(d["glb"]).stat().st_mtime > (bryla.parent / "sklejona.json").stat().st_mtime
                    else "sprzed tekstury")
        r.append({"id": p.name, "model": str(p / f"{p.name}_tekstura.glb"), "sklejona": sklejona,
                  "szkielet_jest": szkielet == "z tekstury", "szkielet": szkielet})
    return r


def _blender(skrypt: str, *arg, env=None) -> subprocess.CompletedProcess:
    return subprocess.run([str(wspolne.BLENDER), "-b", "--factory-startup", "--python", str(PROCES / skrypt), "--", *map(str, arg)],
                          capture_output=True, text=True, env=env or wspolne.env_narzedzi())


def sklej(ids: list[str], log, postep) -> None:
    """zatwierdzone/<ID>/<ID>_tekstura.glb -> 03_clean/<slug>/<slug>.glb (remove_doubles 1e-5)."""
    for n, i in enumerate(ids, 1):
        s = wspolne.slug(i); wy = wspolne.output() / "03_clean" / s / f"{s}.glb"; wy.parent.mkdir(parents=True, exist_ok=True)
        w = _blender("sklej_postac.py", wspolne.output() / "zatwierdzone" / i / f"{i}_tekstura.glb", wy)
        l = next((x for x in w.stdout.splitlines() if x.startswith("@@")), None)
        if l:                                   # znacznik dla karty ruchów: ta bryła jest z tekstury
            wspolne.zapisz_json(wy.parent / "sklejona.json", {"tekstura": str(wspolne.output() / "zatwierdzone" / i / f"{i}_tekstura.glb"),
                                                             "utworzono": time.strftime("%Y-%m-%d %H:%M:%S")})
        log(f"[{n}/{len(ids)}] {i}: {'sklejona ' + l[3:] if l else 'BŁĄD sklejenia'}"); postep(n, len(ids), i, 1, 1)


def element_postaci(i: str) -> dict:
    s = wspolne.slug(i)
    return {"model": str(wspolne.output() / "03_clean" / s / f"{s}.glb"), "id": s, "nadpisz": s, "typ": "czlowiek",
            "kategoria": "character", "manifest_id": i, "manifest": {}}


def do_skutku(elementy: list[dict], ustawienia: dict, log, postep) -> None:
    """Powtarza SkinTokens z kolejnymi temperaturami, aż nazwy kości się udadzą (człowiek: Kimodo (SOMA))."""
    for e in elementy:
        for proba, t in enumerate([0.7, 0.6, 0.8, 0.5, 0.9, 0.4, 0.75, 0.65, 0.55, 0.85, 1.0, 0.45], 1):
            uruchom([e], {**ustawienia, "temperature": t}, log, postep)
            r = wspolne.czytaj_json(_katalog() / f"{e['id']}.json")
            log(f"{e['id']}: próba {proba} (temperatura {t}) – {r.get('kosci')} kości, nazwy: {r.get('nazwy')}")
            if r.get("nazwy") == "Kimodo (SOMA)" or (e.get("typ") not in ("czlowiek", None) and not r.get("uwagi")):
                break


def _zapisz_proces(ident: str, **pola) -> None:
    p = _katalog() / ident / "proces.json"; d = wspolne.czytaj_json(p); d.update(pola); wspolne.zapisz_json(p, d)


def kontrola(idents: list[str], log, postep) -> None:
    """bone_N -> Kosc_N (+ Root), potem kontrola pod Unreala; wynik w 04_szkielet/<id>/proces.json."""
    glb = [str(_katalog() / i / f"{i}.glb") for i in idents]
    _blender("zmien_bone.py", *glb)
    wy = wspolne.TMP / f"kontrola_{os.getpid()}.json"; wy.parent.mkdir(parents=True, exist_ok=True)
    _blender("kontrola_szkieletu.py", wy, *glb)
    w = wspolne.czytaj_json(wy); wy.unlink(missing_ok=True)
    for n, (ID, r) in enumerate(w.items(), 1):
        _zapisz_proces(r["slug"], kontrola={**r, "ok": not r["bledy"]})
        log(f"{ID}: kontrola {'OK' if not r['bledy'] else 'BŁĘDY: ' + '; '.join(r['bledy'])}"); postep(n, len(w), ID, 1, 1)


def wagi(idents: list[str], ustawienia: dict, log, postep) -> None:
    """Usuwa wagi kości końcowych daleko od wierzchołka (próg % wzrostu, K); oryginał -> <id>_przed_wagami.glb."""
    import shutil
    for n, i in enumerate(idents, 1):
        g = _katalog() / i / f"{i}.glb"; kopia = _katalog() / i / f"{i}_przed_wagami.glb"
        if not kopia.exists():
            shutil.copy2(g, kopia)
        w = _blender("wagi_daleko.py", kopia, g, ustawienia.get("proc", 0.08), ustawienia.get("k", 2.5))
        l = next((x for x in w.stdout.splitlines() if x.startswith("@@")), None)
        _zapisz_proces(i, wagi=json.loads(l[3:]) if l else {"blad": (w.stderr or "")[-300:]})
        log(f"[{n}/{len(idents)}] {i}: wagi {l[3:] if l else 'BŁĄD'}"); postep(n, len(idents), i, 1, 1)


def test_ruchu(idents: list[str], log, postep) -> None:
    """Obrót kości startowych o 30°: ciągnięcie (p99 odległości / rozmiar) i rozciągnięte krawędzie – wskazówka dla autora."""
    kat = wspolne.TMP / f"ruch_{os.getpid()}"; kat.mkdir(parents=True, exist_ok=True)
    _blender("test_ruchu.py", *[_katalog() / i / f"{i}.glb" for i in idents], env=wspolne.env_narzedzi(WY=str(kat)))
    for n, i in enumerate(idents, 1):
        d = wspolne.czytaj_json(kat / f"{i}.json")
        if not d:
            log(f"{i}: test ruchu BŁĄD"); continue
        ciag = max(t["daleko_p99"] for t in d["testy"]); rozc = 100 * max(t["rozc_gt3"] for t in d["testy"]) / d["v"]
        _zapisz_proces(i, ruch={"ciagniecie": round(ciag, 3), "rozciagniete_proc": round(rozc, 3), "testy": d["testy"]})
        log(f"{i}: ciągnięcie {ciag * 100:.0f}% · rozciągnięte krawędzie {rozc:.2f}%"); postep(n, len(idents), i, 1, 1)


def uruchom_z_procesem(elementy: list[dict], ustawienia: dict, log, postep) -> None:
    """Szkielet (zwykły albo „do skutku”), a zaraz po nim dla każdej udanej postaci ludzkiej stałe kroki procesu (3.11.2026):
    nazwy bone_N -> Kosc_N + kontrola pod Unreala -> poprawka wag (rozciąganie stóp i dłoni) -> test ruchu."""
    start = time.time()
    (do_skutku if ustawienia.get("do_skutku") else uruchom)(elementy, ustawienia, log, postep)
    if not ustawienia.get("proces_unreal", True):
        return
    gotowe = []
    for e in elementy:
        ident = e.get("nadpisz") or wspolne.slug(e.get("id") or Path(e["model"]).stem)
        r = wspolne.czytaj_json(_katalog() / f"{ident}.json"); g = _katalog() / ident / f"{ident}.glb"
        if g.exists() and g.stat().st_mtime >= start and (e.get("typ") in ("czlowiek", "człowiek") or r.get("typ") == "czlowiek"):
            gotowe.append(ident)
    if not gotowe:
        return
    log(f"proces po szkielecie dla {len(gotowe)}: nazwy + kontrola -> wagi -> test ruchu")
    for i in gotowe:                                   # nowy szkielet = nowa kopia „przed wagami”
        (_katalog() / i / f"{i}_przed_wagami.glb").unlink(missing_ok=True)
    kontrola(gotowe, log, postep)
    wagi(gotowe, {"proc": ustawienia.get("wagi_proc", 0.08), "k": ustawienia.get("wagi_k", 2.5)}, log, postep)
    test_ruchu(gotowe, log, postep)
