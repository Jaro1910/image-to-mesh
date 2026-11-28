"""Karta 3 – Clean mesh (Blender, bez karty graficznej): surowy model -> model gotowy do dalszych kroków.

Wyniki: <output>/03_clean/<id>/<id>.glb, <id>.fbx, podglad.png, raport.json
        <output>/03_clean/<id>.json   raport + ocena (dla UI)
Ustawienia per model (wymiar, origin, decymacja, tekstura, dwustronność) dobierane w kolejności: pole przy modelu >
jawny wybór w UI > manifest > preset kategorii (ui/presety.json) > domyślne UI. Decymacja domyślnie 0 – docelową liczbę
trójkątów robi eksport TRELLIS w karcie 2. Tekstury końcowe robi karta 5 (TRELLIS po częściach). Tylko procesor.
Kategoria `module` z wpisem w configs/moduly.json: po clean normalizacja modułu (scripts/blender/normalizuj_modul.py –
orientacja, boki przycięte na płasko, skala do wymiaru siatki, pivot); plik sprzed normalizacji: <id>_przed_normalizacja.glb.
"""
import json
import subprocess
from pathlib import Path

from . import model3d, wspolne

CODE = wspolne.CODE
SKRYPT = CODE / "scripts/blender/clean_mesh.py"
NORMALIZUJ = CODE / "scripts/blender/normalizuj_modul.py"
DECYMACJA = [0, 100000, 50000, 20000, 5000]
TEKSTURY = [1024, 2048, 4096]
POLYSK_MAX = 0.05            # tekstury matowe: połysk najwyżej 5 % (szorstkość >= 0,95, metaliczność <= 0,05)


def _katalog() -> Path:
    return wspolne.output() / "03_clean"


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
        d["podglad"] = str(k / "podglad.png")
        d["glb"] = str(k / d["pliki"]["glb"]["plik"]) if "glb" in d.get("pliki", {}) else None
        r.append(d)
    return r


def gotowe_z_2() -> list[dict]:
    """Zaakceptowane modele z karty 2, jeszcze nieoczyszczone."""
    zrobione = {d.get("zrodlo") for d in wyniki()}
    return [{"id": m["id"], "model": m["glb"], "podglad": m["po_wycieciu"], **wspolne.pola_assetu(m)}
            for m in model3d.wyniki() if m.get("ocena") == "zaakceptowany" and m["glb"] not in zrobione]


def uruchom(elementy: list[dict], ustawienia: dict, log, postep) -> None:
    """elementy: [{model, id?, wysokosc?, wymiar?, origin?, kategoria?, manifest_id?, manifest?}];
    ustawienia: wysokosc, tris, tex, dwustronny (każde None = wg manifestu/presetu kategorii), formaty,
    glowa (podmiana głowy, gdy przy modelu jest mesh_glowa.glb z kroku 2)."""
    kat = _katalog()
    LOG = wspolne.log_plik("clean")
    zajete = set()
    for nr, e in enumerate(elementy, 1):
        ident = e.get("nadpisz")
        if not ident:
            baza = wspolne.slug(e.get("id") or Path(e["model"]).stem)
            ident, n = baza, 2
            while (kat / f"{ident}.json").exists() or ident in zajete:
                ident, n = f"{baza}_{n}", n + 1
        zajete.add(ident)
        # wysokość wpisana przy modelu / w UI = wymiar z:H; manifest i preset mogą podać inny wymiar (x:, bbox:)
        e = {**e, "wymiar": e.get("wymiar") or (f"z:{float(e['wysokosc']):g}" if e.get("wysokosc") else None)}
        ui = {**ustawienia, "wymiar": f"z:{float(ustawienia['wysokosc']):g}" if ustawienia.get("wysokosc") else None}
        skad = {}
        wymiar, skad["wymiar"] = wspolne.wartosc("wymiar", e, ui, "z:1.0")
        origin, skad["origin"] = wspolne.wartosc("origin", e, ui, "podstawa_srodek")
        tris, skad["tris"] = wspolne.wartosc("tris_clean", e, {"tris_clean": ui.get("tris")}, 0)   # decymację robi TRELLIS w karcie 2
        tex, skad["tex"] = wspolne.wartosc("tex", e, ui, 4096)
        dwustronny, skad["dwustronny"] = wspolne.wartosc("dwustronny", e, ui, True)
        postep(nr, len(elementy), f"{ident} – {wymiar}", 0, 1)
        cmd = [str(wspolne.sc("blender")), "--background", "--factory-startup", "--python", str(SKRYPT), "--",
               "--wejscie", e["model"], "--wyjscie", str(kat / ident), "--id", ident, "--wymiar", str(wymiar),
               "--origin", str(origin), "--tris", str(int(tris)), "--tex", str(int(tex)),
               "--format", *sorted(set(ustawienia.get("formaty", ["glb", "fbx"]))),
               "--dwustronny" if dwustronny else "--jednostronny", "--polysk", str(POLYSK_MAX)]
        glowa = Path(e["model"]).with_name("mesh_glowa.glb")
        if ustawienia.get("glowa", False) and glowa.exists():          # dokładniejsza głowa z kroku 2 (opcjonalnie)
            udzial = (wspolne.czytaj_json(Path(e["model"]).parent.with_suffix(".json")).get("glowa") or {}).get("udzial", 0.18)
            cmd += ["--glowa", str(glowa), "--glowa_udzial", str(udzial)]
        with open(LOG, "ab") as plik_logu:
            wynik = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=plik_logu, text=True, env=wspolne.env_narzedzi())
        linia = next((l for l in wynik.stdout.splitlines() if l.startswith("@@ ")), None)
        if wynik.returncode != 0 or linia is None:
            blad = next((l for l in reversed(wynik.stdout.splitlines()) if l.strip()), "")
            log(f"[{nr}/{len(elementy)}] BŁĄD: {ident}: {blad or 'Blender zakończył się kodem ' + str(wynik.returncode)} (log: {LOG})")
            continue
        raport = json.loads(linia[3:])
        raport.update(ocena=None, ustawienia_skad=skad, **wspolne.pola_assetu(e))
        modul = _modul(e)
        if modul:
            norm = _normalizuj(kat / ident, ident, modul, raport.get("pliki", {}), LOG)
            raport["normalizacja"] = norm
            if "blad" in norm:
                log(f"[{nr}/{len(elementy)}] BŁĄD normalizacji {ident} ({modul}): {norm['blad']} (log: {LOG})")
            else:
                ost = f", UWAGA proporcje osi {norm['ostrzezenie_proporcji']}" if norm["ostrzezenie_proporcji"] else ""
                log(f"[{nr}/{len(elementy)}] moduł {modul}: {norm['wymiar_przed_cm']} -> {norm['wymiar_po_cm']} cm, "
                    f"odchylenie {norm['odchylenie_proporcji_proc']} %{ost}, zamknięta: {'tak' if norm['bryla_zamknieta'] else 'nie'}")
        wspolne.zapisz_json(kat / f"{ident}.json", raport)
        maska = "tak" if raport["maska_alfa"] else "nie"
        gl = raport.get("glowa")
        gl_txt = "" if not gl else (f", głowa: BŁĄD {gl['blad']}" if "blad" in gl else f", głowa podmieniona (dopasowanie {gl['dopasowanie_mm']} mm)")
        log(f"[{nr}/{len(elementy)}] gotowe: {ident} – {raport['wymiary_m']} m ({wymiar} z: {skad['wymiar']}, origin {origin}), "
            f"{raport['trojkaty_po']} trójkątów, maska: {maska}{gl_txt}, {raport['czas_s']} s")
        postep(nr, len(elementy), ident, 1, 1)


def _modul(e: dict) -> str | None:
    """ID modułu z configs/moduly.json dla kategorii `module` (po manifest_id albo id), inaczej None."""
    if (e.get("kategoria") or "").lower() != "module":
        return None
    moduly = wspolne.czytaj_json(wspolne.sc("moduly")).get("moduly", {})
    for kand in (e.get("manifest_id"), e.get("id")):
        if kand and kand in moduly:
            return kand
        if kand:
            trafione = [k for k in moduly if wspolne.slug(k) == wspolne.slug(kand)]
            if trafione:
                return trafione[0]
    return None


def _normalizuj(katalog: Path, ident: str, modul: str, pliki: dict, LOG) -> dict:
    """Normalizacja modułu w miejscu: <id>.glb (i .fbx) zastępuje wynik clean, oryginał -> <id>_przed_normalizacja.glb."""
    glb = katalog / f"{ident}.glb"
    przed = katalog / f"{ident}_przed_normalizacja.glb"
    if not glb.exists():
        return {"blad": "brak GLB z clean"}
    glb.replace(przed)
    cmd = [str(wspolne.sc("blender")), "--background", "--factory-startup", "--python", str(NORMALIZUJ), "--",
           "--wejscie", str(przed), "--wyjscie", str(katalog), "--id", ident, "--modul", modul,
           "--konfig", str(wspolne.sc("moduly")), "--format", *sorted({"glb", *(["fbx"] if "fbx" in pliki else [])})]
    with open(LOG, "ab") as plik_logu:
        w = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=plik_logu, text=True, env=wspolne.env_narzedzi())
    linia = next((l for l in w.stdout.splitlines() if l.startswith("@@ ")), None)
    if w.returncode != 0 or linia is None:
        przed.replace(glb)                              # wynik clean wraca na miejsce
        return {"blad": next((l for l in reversed(w.stdout.splitlines()) if l.strip()), f"kod {w.returncode}")}
    return json.loads(linia[3:])


def otworz_folder(sciezka: str) -> None:
    subprocess.Popen(["xdg-open", sciezka], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
