"""Karta 6 – Eksport do silnika (Unreal Engine 5, Blender bez karty graficznej).

Wejście: zaakceptowane wyniki z karty 5 (oteksturowane: SK_<id> ze szkieletem, SM_<id> statyczne); bez wyniku z karty 5
także z karty 4 (szkielet) i 3 (statyczne). id = id z manifestu bez zmian, gdy jest (manifest_id), inaczej id z pipeline'u.
Wyniki: <output>/07_eksport/<ID>/  SM_<ID>.fbx | SK_<ID>.fbx, T_<ID>_BC.png, T_<ID>_N.png (gdy są normalne),
        T_<ID>_ORM.png, raport.json
        <output>/07_eksport/indeks.json   {"assets": [{id, category, plik_fbx, tekstury[], szkielet, trojkaty,
        wymiary_m, origin, zrodlo_obraz, data, ...}]} – wpis na ID (ponowny eksport nadpisuje)
Licznik względem manifestu: ile ID z manifestu ma plik w indeksie / ile brakuje.
"""
import json
import shutil
import subprocess
import time
from pathlib import Path

from . import clean, postacie, qwen, szkielet, tekstury, wspolne

SKRYPT = wspolne.CODE / "scripts/blender/eksport_unreal.py"
SKALUJ = wspolne.CODE / "scripts/blender/skaluj_postac.py"
KONFIG = wspolne.CODE / "configs/eksport.json"


def wzrost_domyslny(e: dict) -> float | None:
    """Wzrost do eksportu (autor 27.11.2026): tylko postacie ze szkieletem człowieka – configs/wzrost_postaci.json > manifest
    (wymiar „z:H”) > 1,70 m. Inne szkielety (zwierzęta, ptaki…) bez skalowania, chyba że autor wpisze wzrost ręcznie."""
    if e.get("rodzaj") != "szkielet":
        return None
    ident = str(e.get("id_eksportu") or e.get("id"))
    t = wspolne.czytaj_json(wspolne.sc("tabela_wzrostu")).get(ident)
    if isinstance(t, (int, float)):                     # wpis w tabeli (także ręczny dla nie-człowieka)
        return float(t)
    return postacie.wzrost(ident) if e.get("szkielet") in ("czlowiek", "człowiek") else None


def zapisz_wzrost(ident: str, wzrost: float | None) -> dict:
    """Ręczny wzrost z karty eksportu -> configs/wzrost_postaci.json (None = usuń wpis, wraca reguła tabela > manifest > 1,70)."""
    plik = wspolne.sc("tabela_wzrostu"); d = wspolne.czytaj_json(plik)
    if not d and plik.exists() and plik.stat().st_size > 2:
        raise ValueError(f"nie mogę odczytać {plik} – nic nie zapisuję")
    if wzrost is None:
        d.pop(ident, None)
    else:
        if not 0.2 <= wzrost <= 5.0:
            raise ValueError(f"wzrost {wzrost} m poza zakresem 0,2–5 m")
        d[ident] = round(float(wzrost), 3)
    wspolne.zapisz_json(plik, d)
    return {"id": ident, "wzrost": d.get(ident)}


def _katalog() -> Path:
    return wspolne.output() / "07_eksport"


def konfig() -> dict:
    return wspolne.czytaj_json(KONFIG)


def indeks() -> list[dict]:
    if wspolne.output() is None:
        return []
    return wspolne.czytaj_json(_katalog() / "indeks.json").get("assets", [])


def _zapisz_indeks(wpisy: list[dict]) -> None:
    wspolne.zapisz_json(_katalog() / "indeks.json", {"assets": wpisy, "zapisano": time.strftime("%Y-%m-%d %H:%M:%S")})


def id_eksportu(d: dict) -> str:
    return str(d.get("manifest_id") or d.get("id"))


def gotowe() -> list[dict]:
    """Zaakceptowane modele: ze szkieletem z karty 4; statyczne z karty 3, o ile nie mają zaakceptowanego szkieletu."""
    if wspolne.output() is None:
        return []
    w_indeksie = {w["id"]: w for w in indeks()}
    r = []
    rigi = {s["glb"]: s for s in szkielet.wyniki() if s.get("glb")}
    z_tekstur_rig, z_tekstur_clean = set(), set()
    for t in tekstury.wyniki():                                  # karta 5: oteksturowane, ze szkieletem (SK) albo statyczne (SM)
        if t.get("ocena") != "zaakceptowany" or not t.get("glb"):
            continue
        s = rigi.get(t.get("rig") or "", {})
        ze_szk = isinstance(t.get("szkielet"), dict)
        z_tekstur_rig.add(t.get("rig")); z_tekstur_clean.add(t.get("model_clean"))
        r.append({"id": t["id"], "id_eksportu": id_eksportu(t), "model": t["glb"], "podglad": t["podglad"],
                  "rodzaj": "szkielet" if ze_szk else "statyczny", "szkielet": (s.get("typ") if ze_szk and s.get("mapowanie_kosci") else "brak"),
                  "root": ze_szk and t["szkielet"].get("korzen") == "Root", "tekstury_czesci": list((t.get("czesci") or {}).keys()),
                  "origin": wspolne.czytaj_json(Path(t.get("model_clean") or "").parent.with_suffix(".json")).get("origin") if t.get("model_clean") else None,
                  "zrodlo_obraz": _obraz(t), **wspolne.pola_assetu(t)})
    szk = [d for d in szkielet.wyniki() if d.get("ocena") == "zaakceptowany" and d.get("glb") and d["glb"] not in z_tekstur_rig]
    ze_szkieletem = {d.get("model") for d in szk} | z_tekstur_clean
    for d in szk:
        typ = d.get("typ") if d.get("mapowanie_kosci") else "brak"
        r.append({"id": d["id"], "id_eksportu": id_eksportu(d), "model": d["glb"], "podglad": d["poza"], "rodzaj": "szkielet",
                  "szkielet": typ if typ != "inny" else "brak", "root": bool(d.get("root_dodany")),
                  "zrodlo_obraz": _obraz(d), **wspolne.pola_assetu(d)})
    for d in clean.wyniki():
        if d.get("ocena") == "zaakceptowany" and d.get("glb") and d["glb"] not in ze_szkieletem:
            r.append({"id": d["id"], "id_eksportu": id_eksportu(d), "model": d["glb"], "podglad": d["podglad"], "rodzaj": "statyczny",
                      "szkielet": "brak", "origin": d.get("origin"), "zrodlo_obraz": _obraz(d), **wspolne.pola_assetu(d)})
    tabela = wspolne.czytaj_json(wspolne.sc("tabela_wzrostu"))
    for e in r:
        w = w_indeksie.get(e["id_eksportu"])
        e["w_indeksie"] = w["data"] if w else None
        if e["rodzaj"] == "szkielet":
            e["wzrost"] = wzrost_domyslny(e)
            e["wzrost_z_tabeli"] = isinstance(tabela.get(e["id_eksportu"]), (int, float))
    return r


def _obraz(d: dict) -> str | None:
    """Obraz źródłowy (z karty 2) dla wyniku karty 3/4 – przez raporty wstecz."""
    model = d.get("model_clean") or d.get("model") or d.get("zrodlo")
    for _ in range(4):
        if not model:
            return None
        j = Path(model).parent.with_suffix(".json")              # <krok>/<id>/<plik> -> <krok>/<id>.json
        rap = wspolne.czytaj_json(j)
        if not rap:
            return None
        if j.parent.name == "02_model3d":
            return rap.get("zrodlo")
        model = rap.get("model") or rap.get("zrodlo")
    return None


def uruchom(elementy: list[dict], ustawienia: dict, log, postep) -> None:
    """elementy: [{model, id_eksportu, szkielet, kategoria?, manifest?, origin?, zrodlo_obraz?}] (jak z gotowe())."""
    kat = _katalog()
    kat.mkdir(parents=True, exist_ok=True)
    LOG = wspolne.log_plik("eksport")
    osie = konfig().get("UNREAL_OSIE", {})
    if not osie.get("potwierdzone"):
        log(f"UWAGA: osie FBX ({osie.get('axis_forward')}/{osie.get('axis_up')}) niepotwierdzone testem w Unrealu – configs/eksport.json")
    wpisy = {w["id"]: w for w in indeks()}
    for nr, e in enumerate(elementy, 1):
        ident = str(e.get("id_eksportu") or id_eksportu(e))
        cel = kat / ident
        if cel.exists():                                            # ponowny eksport: bez resztek po poprzednim
            shutil.rmtree(cel)
        postep(nr, len(elementy), f"{ident} – eksport FBX + tekstury", 0, 1)
        wejscie = e["model"]; wzrost = None
        cel_wzrost = e.get("wzrost") if "wzrost" in e else wzrost_domyslny(e)
        if e.get("rodzaj") == "szkielet" and cel_wzrost:          # skalowanie do wzrostu (autor 27.11.2026): siatka + szkielet razem, stopy na z = 0
            cel.mkdir(parents=True, exist_ok=True); wyj = cel / "_wzrost.glb"
            postep(nr, len(elementy), f"{ident} – skalowanie do {float(cel_wzrost):.2f} m", 0, 1)
            with open(LOG, "ab") as plik_logu:
                s = subprocess.run([str(wspolne.BLENDER), "--background", "--factory-startup", "--python", str(SKALUJ), "--",
                                    "--wejscie", wejscie, "--wyjscie", str(wyj), "--wzrost", str(float(cel_wzrost))],
                                   stdout=subprocess.PIPE, stderr=plik_logu, text=True, env=wspolne.env_narzedzi())
            l = next((x for x in s.stdout.splitlines() if x.startswith("@@ wzrost")), None)
            if s.returncode != 0 or l is None or not wyj.exists():
                log(f"[{nr}/{len(elementy)}] BŁĄD: {ident}: skalowanie do wzrostu nie powiodło się (log: {LOG})"); continue
            przed, po = (float(x) for x in l.split()[2:5:2])        # „@@ wzrost 1.234 -> 1.620 m (skala …)”
            wzrost = {"cel_m": round(float(cel_wzrost), 3), "przed_m": przed, "po_m": po}
            log(f"[{nr}/{len(elementy)}] {ident}: wzrost {przed:.3f} -> {po:.3f} m")
            wejscie = str(wyj)
        if ustawienia.get("matowienie", True):                  # szorstkość >= 1 - połysk (autor 3.11.2026: próg 0,9)
            cel.mkdir(parents=True, exist_ok=True); zrodlo_mat = wejscie; wejscie = str(cel / "_mat.glb")
            pol = str(konfig().get("unreal", {}).get("matowienie_polysk", 0.10))
            subprocess.run([str(wspolne.BLENDER), "--background", "--factory-startup", "--python", str(wspolne.CODE / "scripts/proces/matowienie.py"),
                            "--", zrodlo_mat, wejscie, pol], capture_output=True, env=wspolne.env_narzedzi())
            if not Path(wejscie).exists():
                log(f"[{nr}/{len(elementy)}] BŁĄD: {ident}: matowienie nie powiodło się"); continue
        cmd = [str(wspolne.BLENDER), "--background", "--factory-startup", "--python", str(SKRYPT), "--",
               "--wejscie", wejscie, "--wyjscie", str(cel), "--id", ident, "--szkielet", e.get("szkielet") or "brak"]
        with open(LOG, "ab") as plik_logu:
            w = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=plik_logu, text=True, env=wspolne.env_narzedzi())
        linia = next((l for l in w.stdout.splitlines() if l.startswith("@@ ")), None)
        if w.returncode != 0 or linia is None:
            blad = next((l for l in reversed(w.stdout.splitlines()) if l.strip()), "")
            log(f"[{nr}/{len(elementy)}] BŁĄD: {ident}: {blad or 'Blender kod ' + str(w.returncode)} (log: {LOG})")
            continue
        raport = json.loads(linia[3:])
        Path(cel / "_mat.glb").unlink(missing_ok=True); Path(cel / "_wzrost.glb").unlink(missing_ok=True)
        if wzrost:
            raport["wzrost"] = wzrost
            wspolne.zapisz_json(cel / "raport.json", {**wspolne.czytaj_json(cel / "raport.json"), "wzrost": wzrost})
        wpisy[ident] = {"grupa": (e.get("manifest") or {}).get("group"), "id": ident, "category": e.get("kategoria"), "plik_fbx": f"{ident}/{raport['plik_fbx']}",
                        "tekstury": [f"{ident}/{t}" for t in raport["tekstury"]], "szkielet": raport["szkielet"],
                        "trojkaty": raport["trojkaty"], "wymiary_m": raport["wymiary_m"],
                        "origin": e.get("origin") or (e.get("manifest") or {}).get("origin") or wspolne.preset(e.get("kategoria")).get("origin") or "podstawa_srodek",
                        "zrodlo_obraz": e.get("zrodlo_obraz"), "zrodlo_model": e["model"], "id_pipeline": e.get("id"),
                        "data": time.strftime("%Y-%m-%d %H:%M:%S"), "osie": raport["osie"],
                        "kosci": raport.get("kosci"), "korzen": raport.get("korzen"), "wzrost": wzrost}
        _zapisz_indeks(sorted(wpisy.values(), key=lambda x: x["id"]))
        log(f"[{nr}/{len(elementy)}] gotowe: {ident} – {raport['plik_fbx']} ({raport['fbx_mb']} MB), "
            f"tekstur: {len(raport['tekstury'])}, {raport['trojkaty']} trójkątów, {raport['wymiary_m']} m"
            + (f", szkielet {raport['szkielet']} (korzeń {raport.get('korzen')})" if raport.get("kosci") else "")
            + (f", wzrost {wzrost['przed_m']:.2f} -> {wzrost['po_m']:.2f} m" if wzrost else ""))
        postep(nr, len(elementy), ident, 1, 1)


def licznik(manifest: str | None) -> dict:
    """Ile ID z manifestu ma plik w indeksie, ile brakuje (lista)."""
    if not manifest:
        return {"manifest": None}
    try:
        ids = [a["id"] for a in qwen.czytaj_manifest(manifest)]
    except (OSError, ValueError) as e:
        return {"manifest": manifest, "blad": f"nie mogę wczytać manifestu: {e}"}
    w = {x["id"] for x in indeks() if Path(wspolne.output() / "07_eksport" / x.get("plik_fbx", "")).is_file()}
    brak = [i for i in ids if i not in w]
    return {"manifest": manifest, "w_manifescie": len(ids), "wyeksportowane": len(ids) - len(brak), "brakuje": brak,
            "spoza_manifestu": sorted(w - set(ids))}


def test_fbx(ids: list[str], log, postep) -> None:
    """Test eksportu bez Unreala (autor 27.11.2026): scripts/blender/test_fbx.py na 07_eksport/<ID>/ – wczytanie FBX, wymiary = raport,
    podstawa na z = 0, tekstury BC/ORM, szkielet (Root, wagi). Wynik: 07_eksport/<ID>/test_fbx.json + pole „test_fbx” w indeksie."""
    kat = _katalog(); katalogi = [str(kat / i) for i in ids if (kat / i).is_dir()]
    if not katalogi:
        log("test FBX: brak wyeksportowanych katalogów dla zaznaczonych ID"); return
    LOG = wspolne.log_plik("test_fbx"); nr = [0]
    wyniki = {}

    def linia(l):
        if l.startswith("@@ "):
            d = json.loads(l[3:]); wyniki[d["id"]] = d; nr[0] += 1
            postep(nr[0], len(katalogi), d["id"], nr[0], len(katalogi))
            log(f"[{nr[0]}/{len(katalogi)}] {d['id']}: {'OK' if d['ok'] else 'BŁĄD: ' + '; '.join(d['bledy'])}"
                + (f" | uwagi: {'; '.join(d['uwagi'])}" if d["uwagi"] else "") + (f" | {d.get('wymiary_cm_unreal')} cm" if d.get("wymiary_cm_unreal") else ""))
    wspolne.na_zywo([str(wspolne.BLENDER), "-b", "--factory-startup", "--python", str(wspolne.CODE / "scripts/blender/test_fbx.py"), "--", *katalogi],
                    log, LOG, filtr=lambda l: False, na_linie=linia, env=wspolne.env_narzedzi())
    wpisy = {w["id"]: w for w in indeks()}
    for i, d in wyniki.items():
        if i in wpisy:
            wpisy[i]["test_fbx"] = {"ok": d["ok"], "bledy": d["bledy"], "uwagi": d["uwagi"], "data": time.strftime("%Y-%m-%d %H:%M:%S")}
    _zapisz_indeks(sorted(wpisy.values(), key=lambda x: x["id"]))
    log(f"test FBX: {sum(d['ok'] for d in wyniki.values())}/{len(katalogi)} gotowe do Unreala (bez błędów)")
