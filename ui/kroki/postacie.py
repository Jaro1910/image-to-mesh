"""Karta tekstur postaci (proces 1–3.11.2026): profile Qwen -> wybór / lustro -> korekta koloru w pasach -> tekstura z 4 widoków ->
dopasowanie twarzy po nosie (gdy MediaPipe nie widzi twarzy na bryle) -> zatwierdzenie.

Foldery (w output): zaakceptowane/<ID>/ (przód, tył, profile, tekstura) -> zatwierdzone/<ID>/; 05_tekstury/4widoki/<slug>/ (rendery,
qwen_boki/), 05_tekstury/4w_tekstury/<slug>/ (przebieg tekstury), 05_tekstury/korekty/<slug>/ (korekty koloru + kopie poprzednich plików).
Nic nie jest kasowane: stare profile i rendery idą do qwen_boki/stare_<czas>/, podmieniane pliki do korekty/<slug>/kopie_<czas>/."""
import json
import shutil
import subprocess
import time
from pathlib import Path

import cv2
import numpy as np

from . import wspolne

CODE = wspolne.CODE; PIP = CODE / "pipeline_postacie"; PROCES = CODE / "scripts/proces"


def _o() -> Path:
    return wspolne.output()


def _z_karty2() -> list[dict]:
    """Postacie przeprowadzone przez karty programu: zaakceptowana bryła z karty 2 z widokiem przód + tył."""
    from . import model3d
    return [d for d in model3d.wyniki() if d.get("ocena") == "zaakceptowany" and d.get("tyl") and Path(d.get("tyl") or "").exists()]


def wzrost(i: str) -> float:
    """configs/wzrost_postaci.json > manifest (pole wymiar „z:H”) > 1,70 m."""
    t = wspolne.czytaj_json(wspolne.sc("tabela_wzrostu")).get(i)
    if isinstance(t, (int, float)):
        return float(t)
    for d in _z_karty2():
        if d["id"] == i:
            w = str(((d.get("manifest") or {}).get("wymiar")) or "")
            if w.startswith("z:"):
                try:
                    return float(w[2:])
                except ValueError:
                    pass
    return 1.70


def _przygotuj(i: str) -> None:
    """Postać z kart programu -> zaakceptowane/<ID>/ (przód, tył) i postacie_zatwierdzone/ (referencja Qwena); bryła z 02_model3d."""
    if (_o() / "zaakceptowane" / i).exists() or (_o() / "zatwierdzone" / i).exists():
        return
    d = next((x for x in _z_karty2() if x["id"] == i), None)
    if d is None:
        raise RuntimeError(f"{i}: brak zaakceptowanej bryły z przodem i tyłem")
    Z = _o() / "zaakceptowane" / i; Z.mkdir(parents=True); P = _o() / "postacie_zatwierdzone"; P.mkdir(exist_ok=True)
    for v, src in (("przod", d["zrodlo"]), ("tyl", d["tyl"])):
        shutil.copy2(src, Z / f"{i}_{v}.png")
        if not (P / f"{i}_{v}.png").exists():
            shutil.copy2(src, P / f"{i}_{v}.png")


def lista() -> list[dict]:
    r = []
    znane = {p.name for st in ("zaakceptowane", "zatwierdzone") if (_o() / st).exists() for p in (_o() / st).iterdir()}
    for d in _z_karty2():
        if d["id"] not in znane:
            r.append({"id": d["id"], "stan": "z karty 2 (bryła)", "folder": None, "tekstura": None, "tekstura_czas": None, "profile": [],
                      "nowe_profile": [v for v in ("profil_lewy", "profil_prawy") if (_o() / "05_tekstury/4widoki" / wspolne.slug(d["id"]) / "qwen_boki" / f"{v}_qwen_ok.png").exists()],
                      "kierunek": {}, "przod": d.get("zrodlo")})
    for stan in ("zaakceptowane", "zatwierdzone"):
        k = _o() / stan
        if not k.exists():
            continue
        for p in sorted(k.iterdir()):
            if not p.is_dir():
                continue
            i = p.name; s = wspolne.slug(i); q = _o() / "05_tekstury/4widoki" / s / "qwen_boki"; t = p / f"{i}_tekstura.glb"
            r.append({"id": i, "stan": stan, "folder": str(p), "tekstura": str(t) if t.exists() else None,
                      "tekstura_czas": time.strftime("%d.%m %H:%M", time.localtime(t.stat().st_mtime)) if t.exists() else None,
                      "profile": [v for v in ("profil_lewy", "profil_prawy") if (p / f"{i}_{v}_qwen.png").exists()],
                      "nowe_profile": [v for v in ("profil_lewy", "profil_prawy") if (q / f"{v}_qwen_ok.png").exists()],
                      "kierunek": wspolne.czytaj_json(q / "kierunek.json"), "przod": str(p / f"{i}_przod.png"), "kolory": _stan_kolorow(i)})
    return r


def _stan_kolorow(i: str) -> str:
    d = wspolne.czytaj_json(_o() / "05_tekstury/korekty" / wspolne.slug(i) / "kolor_stan.json")
    if not d:
        return "–"
    return {True: "przyjęte", False: "bez dopasowania"}.get(d.get("przyjety"), "do oceny") + f" ({str(d.get('policzono', ''))[11:16]})"


def podglad_profili(i: str) -> dict:
    """Obrazy do oceny przed przyjęciem: przód, tył, render bryły, surowy Qwen, wynik po kontroli kierunku, obecnie przyjęte."""
    s = wspolne.slug(i); Q = _o() / "05_tekstury/4widoki" / s / "qwen_boki"
    Z = next((p for p in (_o() / "zaakceptowane" / i, _o() / "zatwierdzone" / i) if p.exists()), None)
    d = next((x for x in _z_karty2() if x["id"] == i), {})
    ist = lambda p: str(p) if p and Path(p).exists() else None
    K = _o() / "05_tekstury/korekty" / s; W = _o() / "05_tekstury/4w_tekstury" / s / "podglad_kolor.jpg"
    r = {"id": i, "kierunek": wspolne.czytaj_json(Q / "kierunek.json"), "weryfikacja": wspolne.czytaj_json(Q / "weryfikacja_iou.json"),
         "kolor_stary": {"podglad": str(W), "czas": time.strftime("%d.%m %H:%M", time.localtime(W.stat().st_mtime)),
                         "wynik": wspolne.czytaj_json(W.parent / "kolor_material.json").get("widoki", {})} if W.exists() else None,
         "kolor": {"podglad": ist(K / "porownanie.png") if (K / "kolor_stan.json").exists() else None, **wspolne.czytaj_json(K / "kolor_stan.json")},
         "przod": ist(Z / f"{i}_przod.png" if Z else d.get("zrodlo")), "tyl": ist(Z / f"{i}_tyl.png" if Z else d.get("tyl")), "widoki": {}}
    for v in ("profil_lewy", "profil_prawy"):
        r["widoki"][v] = {"render": ist(Q / f"render_{v}.png"), "qwen": ist(Q / f"{v}_qwen.png"), "wynik": ist(Q / f"{v}_qwen_ok.png"),
                          "seed": wspolne.czytaj_json(Q / f"{v}_qwen.json").get("seed"),
                          "przyjety": ist(Z / f"{i}_{v}_qwen.png") if Z else None}
    return r


def _kopia(i: str, *pliki: Path) -> Path:
    k = _o() / "05_tekstury/korekty" / wspolne.slug(i) / f"kopie_{time.strftime('%m%d_%H%M%S')}"; k.mkdir(parents=True, exist_ok=True)
    for p in pliki:
        if p.exists():
            shutil.copy2(p, k / p.name)
    return k


def profile(ids: list[str], widoki: list[str], seed: int, log, postep, od_nowa: bool = True) -> None:
    """Świeże rendery bryły i nowe profile z Qwena; stare rendery i profile -> qwen_boki/stare_<czas>/.
    od_nowa=False („dokończ przerwane”): gotowe profile i rendery zostają, Qwen robi tylko brakujące + kontrola kierunku."""
    for i in ids:
        _przygotuj(i)
    for i in (ids if od_nowa else []):
        s = wspolne.slug(i); K = _o() / "05_tekstury/4widoki" / s; Q = K / "qwen_boki"
        if K.exists():
            st = Q / f"stare_{time.strftime('%m%d_%H%M%S')}"; st.mkdir(parents=True, exist_ok=True)
            # tylko wybrane profile: niezaznaczony zachowuje render, wynik Qwena i kontrolę kierunku (kierunek.json kopiowany, scalany po przebiegu)
            if (Q / "kierunek.json").exists():
                shutil.copy2(Q / "kierunek.json", st / "kierunek.json")
            for p in [*K.glob("wzorzec_*.png"), K / "kadr.json", Q / "referencja_przod_tyl.png",
                      *[Q / f"render_{v}.png" for v in widoki], *[x for v in widoki for x in Q.glob(f"{v}_qwen*")]]:
                if p.exists():
                    shutil.move(str(p), st / p.name)
    stary_kier = {i: wspolne.czytaj_json(_o() / "05_tekstury/4widoki" / wspolne.slug(i) / "qwen_boki" / "kierunek.json") for i in ids}
    LOG = wspolne.log_plik("profile"); ile = len(ids) * len(widoki); zrob = [0]
    postep(0, ile, "Qwen: rendery i referencje", 0, 1)

    def linia(l):
        if " / profil_" in l and "(seed" in l:                # „[n/N] ID / profil_x (seed s): 138 s” – gotowy profil
            zrob[0] += 1; postep(zrob[0], ile, l.split("] ", 1)[-1].split(" (seed")[0], zrob[0], ile)
    kod, wyj = wspolne.na_zywo([wspolne.sc("python_trellis"), PROCES / "profile_kolejka.py", "--widoki", ",".join(widoki), "--seed", seed, *ids], log, LOG,
                               filtr=lambda l: any(k in l for k in ("rendery", "Qwen gotowy", " / profil_", "kierunek", "ODRZUCONA", "BŁĄD", "błędy Qwen")),
                               na_linie=linia, cwd=str(CODE), env=wspolne.env_narzedzi(PYTORCH_CUDA_ALLOC_CONF="expandable_segments:True"))
    for i in ids:                                          # kontrola kierunku niezaznaczonego profilu zostaje
        p = _o() / "05_tekstury/4widoki" / wspolne.slug(i) / "qwen_boki" / "kierunek.json"
        nowy = wspolne.czytaj_json(p); zachowane = {v: w for v, w in stary_kier[i].items() if v not in widoki}
        if zachowane:
            wspolne.zapisz_json(p, {**zachowane, **{v: w for v, w in nowy.items() if v in widoki}})
    log(f"profile: {'gotowe' if 'KONIEC_PROFILI' in wyj else 'BŁĄD (log: ' + str(LOG) + ')'} – arkusz: 05_tekstury/arkusz_widoki_qwen_01.jpg")
    if "KONIEC_PROFILI" not in wyj:
        return
    # weryfikacja (autor 27.11.2026): kroki 3–5 z profile_partia.py – upscale, dopasowanie do wzorca bryły, pokrycie >= 98 %,
    # poniżej druga próba Qwena seedem 7, zostaje lepsza (scripts/proces/profile_weryfikacja.py)
    for i in ids:                                          # świeży przebieg: stara weryfikacja i druga próba do stare_<czas>/
        Q = _o() / "05_tekstury/4widoki" / wspolne.slug(i) / "qwen_boki"
        st = next(iter(sorted(Q.glob("stare_*"), reverse=True)), None) if od_nowa else None
        for p in ([Q / "weryfikacja_iou.json", Q.parent / "weryfikacja", *[x for v in widoki for x in Q.glob(f"{v}_qwen*_s7*")],
                   *[Q / f"{v}_qwen_ok_s42.png" for v in widoki]] if st else []):
            if p.exists():
                shutil.move(str(p), st / p.name)
    LOGW = wspolne.log_plik("profile_weryfikacja"); zrob[0] = 0
    postep(0, ile, "weryfikacja profili (pokrycie ≥ 98 %)", 0, 1)

    def linia_w(l):
        if "pokrycie" in l and " / profil_" in l:
            zrob[0] += 1; postep(min(zrob[0], ile), ile, l.split("] ", 1)[-1][:60], min(zrob[0], ile), ile)
    kod, wyj = wspolne.na_zywo([wspolne.sc("python_trellis"), "-u", PROCES / "profile_weryfikacja.py", "--widoki", ",".join(widoki), *ids], log, LOGW,
                               filtr=lambda l: any(k in l for k in ("pokrycie", "druga próba", "Qwen gotowy", "BŁĄD", "przeszło", "odrzucony")),
                               na_linie=linia_w, cwd=str(CODE), env=wspolne.env_narzedzi(PYTORCH_CUDA_ALLOC_CONF="expandable_segments:True"))
    log(f"weryfikacja: {'gotowe' if 'KONIEC_WERYFIKACJI' in wyj else 'BŁĄD (log: ' + str(LOGW) + ')'} – arkusz: 05_tekstury/arkusz_weryfikacji_01.jpg")


def przyjmij_profile(i: str, lewy: str, prawy: str) -> dict:
    """lewy/prawy: 'qwen' (nowy z qwen_boki), 'lustro' (lustrzane odbicie drugiego, już wybranego), 'bez_zmian'."""
    _przygotuj(i)
    s = wspolne.slug(i); Q = _o() / "05_tekstury/4widoki" / s / "qwen_boki"; Z = next(p for p in (_o() / "zaakceptowane" / i, _o() / "zatwierdzone" / i) if p.exists())
    cel = {"profil_lewy": Z / f"{i}_profil_lewy_qwen.png", "profil_prawy": Z / f"{i}_profil_prawy_qwen.png"}
    kop = _kopia(i, *cel.values())
    wyb = {"profil_lewy": lewy, "profil_prawy": prawy}
    for v, w in wyb.items():
        if w == "qwen":
            shutil.copy2(Q / f"{v}_qwen_ok.png", cel[v])
    for v, w in wyb.items():
        if w == "lustro":
            drugi = cel["profil_prawy" if v == "profil_lewy" else "profil_lewy"]
            cv2.imwrite(str(cel[v]), cv2.flip(cv2.imread(str(drugi)), 1))
    return {"ok": True, "kopia": str(kop)}


METODY_KOLORU = ("materialy", "pasy")     # materialy – domyślna od 27.11.2026 (test 12 zaakceptowany przez autora)


def korekta(i: str, od: float | None = None, do: float | None = None, metoda: str = "materialy") -> dict:
    """Korekta koloru profili do przodu. metoda „materialy” (scripts/proces/kolor_materialy.py, test 12 z 27.11.2026): przedmioty
    z SegFormera dzielone na 2–3 materiały, każdy z własną jasnością, nasyceniem, barwą, krzywą tonów i detalami jak na przodzie
    -> *_qwen_kolor.png; metoda „pasy” (kolor_pasy.py, 14 pasów wysokości, pasy OD–DO do tyłu) -> *_qwen_pasy.png. Obraz porównawczy."""
    _przygotuj(i)
    s = wspolne.slug(i); K = _o() / "05_tekstury/korekty" / s; K.mkdir(parents=True, exist_ok=True)
    Z = next(p for p in (_o() / "zaakceptowane" / i, _o() / "zatwierdzone" / i) if p.exists()); k = []
    if metoda == "materialy":
        w = subprocess.run([str(wspolne.sc("python_trellis")), "-u", str(PROCES / "kolor_materialy.py"), "--program", str(K), i, str(Z / f"{i}_przod.png"), str(Z / f"{i}_tyl.png"),
                            str(Z / f"{i}_profil_lewy_qwen.png"), str(Z / f"{i}_profil_prawy_qwen.png")],
                           capture_output=True, text=True, env=wspolne.env_narzedzi(CUDA_VISIBLE_DEVICES="2"))
        if w.returncode or "KONIEC_KOLORU" not in w.stdout:
            raise RuntimeError("korekta koloru (materiały): " + (w.stderr or w.stdout)[-300:])
        wspolne.zapisz_json(K / "metoda.json", {"metoda": "materialy", "policzono": time.strftime("%Y-%m-%d %H:%M:%S")})
        return {"ok": True, "porownanie": str(K / "porownanie.png"), "metoda": "materialy"}
    w = subprocess.run([str(wspolne.sc("python_trellis")), "-I", str(PROCES / "kolor_pasy.py"), i, str(K), *([str(od), str(do)] if od is not None and do is not None else [])],
                       capture_output=True, text=True, env=wspolne.env_narzedzi(ZRODLO=str(Z)))
    if w.returncode:
        raise RuntimeError("korekta koloru: " + (w.stderr or w.stdout)[-300:])
    for p, n in ((Z / f"{i}_przod.png", "przod"), (Z / f"{i}_profil_lewy_qwen.png", "lewy"), (K / f"{i}_profil_lewy_qwen_pasy.png", "lewy POPRAWIONY"),
                 (Z / f"{i}_profil_prawy_qwen.png", "prawy"), (K / f"{i}_profil_prawy_qwen_pasy.png", "prawy POPRAWIONY"), (Z / f"{i}_tyl.png", "tyl")):
        x = cv2.imread(str(p))
        if x is None:
            continue
        x = cv2.resize(x, (int(x.shape[1] * 650 / x.shape[0]), 650)); cv2.putText(x, f"{i} {n}", (8, 26), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2); k.append(x)
    por = K / "porownanie.png"; cv2.imwrite(str(por), np.hstack(k))
    wspolne.zapisz_json(K / "metoda.json", {"metoda": "pasy", "policzono": time.strftime("%Y-%m-%d %H:%M:%S")})
    return {"ok": True, "porownanie": str(por), "metoda": "pasy"}


def przyjmij_korekte(i: str, strony: list[str], lustro: str | None = None) -> dict:
    """strony: ['lewy','prawy'] – które poprawione profile wstawić; lustro: 'lewy'|'prawy' = ten profil jako odbicie drugiego (po korekcie)."""
    s = wspolne.slug(i); K = _o() / "05_tekstury/korekty" / s; Z = next(p for p in (_o() / "zaakceptowane" / i, _o() / "zatwierdzone" / i) if p.exists())
    kop = _kopia(i, Z / f"{i}_profil_lewy_qwen.png", Z / f"{i}_profil_prawy_qwen.png", Z / f"{i}_tekstura.glb")
    przyr = "_kolor" if wspolne.czytaj_json(K / "metoda.json").get("metoda", "pasy") == "materialy" else "_pasy"   # ostatnio policzona metoda
    for st in strony:
        shutil.copy2(K / f"{i}_profil_{st}_qwen{przyr}.png", Z / f"{i}_profil_{st}_qwen.png")
    if lustro in ("lewy", "prawy"):
        drugi = "prawy" if lustro == "lewy" else "lewy"
        cv2.imwrite(str(Z / f"{i}_profil_{lustro}_qwen.png"), cv2.flip(cv2.imread(str(Z / f"{i}_profil_{drugi}_qwen.png")), 1))
    return {"ok": True, "kopia": str(kop)}


def kolor(ids: list[str], log, postep, od: float | None = None, do: float | None = None, metoda: str = "materialy") -> None:
    """Krok „Dopasuj kolory” – metoda pasami (kolor_pasy.py, jak przy ręcznych poprawkach): kolor profili dopasowany do przodu
    w 14 pasach wysokości; opcjonalnie pasy OD–DO (np. spódnica 0.36–0.93) do tyłu. Wynik w 05_tekstury/korekty/<slug>/
    (*_pasy.png, porownanie.png); przyjęte profile bez zmian do „Przyjmij kolory”. kolor_material.py nieużywany (autor 3.11.2026:
    nie zmieniał kolorów – nie znajdował materiału przodu na profilu)."""
    for n, i in enumerate(ids, 1):
        postep(n, len(ids), i, 0, 1)
        Zp = next((p for p in (_o() / "zaakceptowane" / i, _o() / "zatwierdzone" / i) if p.exists()), None)
        brak = [v for v in ("lewy", "prawy") if not Zp or not (Zp / f"{i}_profil_{v}_qwen.png").exists()]
        if brak:
            log(f"[{n}/{len(ids)}] {i}: BŁĄD – brak przyjętego profilu {', '.join(brak)}. Najpierw „Profile Qwen”, potem „Przyjmij profile”."); continue
        try:
            korekta(i, od, do, metoda)
        except RuntimeError as e:
            log(f"[{n}/{len(ids)}] {i}: BŁĄD dopasowania kolorów – {e}"); continue
        wspolne.zapisz_json(_o() / "05_tekstury/korekty" / wspolne.slug(i) / "kolor_stan.json",
                            {"przyjety": None, "metoda": metoda, "od": od, "do": do, "policzono": time.strftime("%Y-%m-%d %H:%M:%S")})
        postep(n, len(ids), i, 1, 1)
        log(f"[{n}/{len(ids)}] {i}: kolory dopasowane {'po materiałach' if metoda == 'materialy' else 'pasami'}{f' (pasy {od}–{do} do tyłu)' if od is not None and metoda == 'pasy' else ''} – obejrzyj w panelu postaci i wybierz „Przyjmij kolory” albo „Bez dopasowania”")


def przyjmij_kolor(i: str, tak: bool) -> dict:
    """Przyjęcie: poprawione (materiały / pasy) profile -> przyjęte profile postaci (stare do kopii w korekty/<slug>/)."""
    p = _o() / "05_tekstury/korekty" / wspolne.slug(i) / "kolor_stan.json"
    if not p.exists():
        raise RuntimeError(f"{i}: najpierw „Dopasuj kolory”")
    d = wspolne.czytaj_json(p)
    if tak and d.get("przyjety") is not True:
        przyjmij_korekte(i, ["lewy", "prawy"])
    d.update(przyjety=tak, oceniono=time.strftime("%Y-%m-%d %H:%M:%S")); wspolne.zapisz_json(p, d)
    return d


def tekstura(ids: list[str], ustawienia: dict, log, postep) -> None:
    """przebieg_postaci.py (upscale, rejestracja, twarz, warstwy); kolory profili poprawione wcześniej pasami („Dopasuj kolory”), bez --kolor. Wynik -> <ID>_tekstura.glb."""
    for n, i in enumerate(ids, 1):
        s = wspolne.slug(i); postep(n, len(ids), i, 0, 1); _przygotuj(i)
        Zp = next(p for p in (_o() / "zaakceptowane" / i, _o() / "zatwierdzone" / i) if p.exists())
        brak = [v for v in ("lewy", "prawy") if not (Zp / f"{i}_profil_{v}_qwen.png").exists()]
        if brak:
            log(f"[{n}/{len(ids)}] {i}: BŁĄD – brak przyjętego profilu {', '.join(brak)}. Najpierw „Profile Qwen”, potem „Przyjmij profile” (nowy z Qwena / lustro)."); continue
        st = wspolne.czytaj_json(_o() / "05_tekstury/korekty" / s / "kolor_stan.json")
        log(f"[{n}/{len(ids)}] {i}: tekstura z profili {'z dopasowanymi kolorami (' + str(st.get('metoda', 'pasy')) + ', przyjęte ' + str(st.get('oceniono')) + ')' if st.get('przyjety') is True else 'bez dopasowania kolorów'}")
        z_kolorem = st.get("przyjety") is True
        cmd = [str(wspolne.sc("python_trellis")), str(PIP / "przebieg_postaci.py"), i, "--wyjscie", "4w_tekstury",
               "--dociagniecie", ustawienia.get("dociagniecie", "zawsze")]
        KROKI_T = ("bryla_wzorce", "upscale", "wypelnij_przod", "wypelnij_tyl", "nos", "kolor", "dociagniecie", "przod_tyl", "maska_twarzy", "tekstura", "podglad")
        nr = [0]

        def linia(l, i=i):
            k = next((x for x in KROKI_T if f" {x} " in l), None)
            if k:
                nr[0] += 1; postep(nr[0], len(KROKI_T), f"{i}: {k}", nr[0], len(KROKI_T))
        kod, wyj = wspolne.na_zywo(cmd, lambda t, i=i: log(f"{i}: {t}"), wspolne.log_plik("tekstury_postaci"),
                                   filtr=lambda l: l[:2].isdigit() or "BŁĄD" in l or "KONIEC" in l, na_linie=linia,
                                   cwd=str(CODE), env=wspolne.env_narzedzi(WZROST_M=wzrost(i)))
        glb = _o() / "05_tekstury/4w_tekstury" / s / f"{s}_tekstura.glb"
        Z = next(p for p in (_o() / "zaakceptowane" / i, _o() / "zatwierdzone" / i) if p.exists())
        if "KONIEC_TEKSTURY" in wyj and glb.exists():
            shutil.copy2(glb, Z / f"{i}_tekstura.glb"); log(f"[{n}/{len(ids)}] {i}: tekstura gotowa{' (z dopasowaniem kolorów)' if z_kolorem else ''}")
        else:
            ogon = wspolne.log_plik("tekstury_postaci").read_text(errors="replace")[-400:] if wspolne.log_plik("tekstury_postaci").exists() else ""
            log(f"[{n}/{len(ids)}] {i}: BŁĄD tekstury – {(wyj.strip()[-200:] or ogon.strip().splitlines()[-1] if (wyj.strip() or ogon.strip()) else 'brak opisu')} (pełny opis: logi/tekstury_postaci.log)")


def _metoda_twarzy(K: Path) -> str | None:
    """Metoda dopasowania twarzy z ostatniego kroku przod_tyl przebiegu tekstury (przebieg.log), np. „BRAK TWARZY NA BRYLE”."""
    p = K / "przebieg.log"
    if not p.exists():
        return None
    linie = p.read_text(errors="replace").splitlines(); wyn = None
    for n, l in enumerate(linie):
        if l.startswith("=== przod_tyl"):
            wyn = next((json.loads(x[3:]) for x in linie[n + 1:n + 40] if x.startswith("@@ ")), wyn)
    return ((wyn or {}).get("przod", {}).get("twarz") or {}).get("metoda")


def twarz_nos(ids: list[str], log, postep) -> None:
    """Gdy MediaPipe nie widzi twarzy na renderze bryły: przód rejestrowany po nosie zdjęcia (MediaPipe) do nosa bryły (nos_bryly.py),
    potem maska twarzy, warstwy tekstury i podgląd – w katalogu ostatniego przebiegu (4w_tekstury/<slug>/)."""
    for n, i in enumerate(ids, 1):
        s = wspolne.slug(i); K = _o() / "05_tekstury/4w_tekstury" / s; nos = wspolne.czytaj_json(K / "nos_przod.json")
        if not nos:
            log(f"{i}: brak przebiegu tekstury (nos_przod.json) – najpierw tekstura"); continue
        metoda = _metoda_twarzy(K)
        if metoda == "punkty twarzy: bryla i zdjecie":       # tekstura znalazła twarz na bryle – nos przesunąłby dobrą twarz (podwójne brwi, 3.11.2026)
            log(f"[{n}/{len(ids)}] {i}: POMINIĘTA – tekstura znalazła twarz na bryle ({metoda}), twarz jest już dopasowana po punktach twarzy. "
                f"„Twarz po nosie” tylko przy „BRAK TWARZY NA BRYLE”."); continue
        _kopia(i, K / "przod_rej.png", K / f"{s}_tekstura.glb")
        kroki = [[str(wspolne.sc("python_mediapipe")), "-I", str(PIP / "rejestruj_widok.py"), str(K / "wzorzec_przod.png"), str(K / f"{i}_przod_4k.png"), str(K / f"{i}_przod_wyp.png"),
                  str(K / "przod_rej.png"), "--bez_glowy", "--nos", str(nos["u"]), str(nos["v"])],
                 [str(wspolne.sc("python_mediapipe")), str(PIP / "maska_twarzy.py"), str(K)],
                 [str(wspolne.BLENDER), "-b", "--factory-startup", "--python-exit-code", "1", "-t", "12", "--python", str(PIP / "tekstura_tlo.py"), "--", s]]
        ok = True
        for c in kroki:
            w = subprocess.run(c, capture_output=True, text=True, cwd=str(K), env=wspolne.env_narzedzi(KATALOG_4W=str(K.parent), CUDA_VISIBLE_DEVICES=""))
            if w.returncode:
                ok = False; nazwa = Path(c[2]).name if c[0] != str(wspolne.BLENDER) else "tekstura_tlo.py"
                log(f"{i}: BŁĄD {nazwa}: {(w.stderr or w.stdout)[-200:]}"); break
            l = next((x for x in w.stdout.splitlines() if '"twarz"' in x), "")
            if l:
                log(f"{i}: " + l[l.find('"twarz"'):][:160])
        if ok:
            Z = next(p for p in (_o() / "zaakceptowane" / i, _o() / "zatwierdzone" / i) if p.exists())
            shutil.copy2(K / f"{s}_tekstura.glb", Z / f"{i}_tekstura.glb"); log(f"[{n}/{len(ids)}] {i}: twarz dopasowana po nosie, tekstura podmieniona")
        postep(n, len(ids), i, 1, 1)


def zatwierdz(ids: list[str]) -> list[str]:
    """zaakceptowane/<ID> -> zatwierdzone/<ID> (bez nadpisywania)."""
    r = []
    for i in ids:
        a, b = _o() / "zaakceptowane" / i, _o() / "zatwierdzone" / i
        if a.exists() and not b.exists():
            b.parent.mkdir(exist_ok=True); shutil.move(str(a), b); r.append(i)
    return r
