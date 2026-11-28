"""Karta 1 – Qwen-Image 2.1: generowanie (pojedynczo / batch z manifestu) i edycja (grafika -> render 3D, opcjonalnie tył).

Wyniki:  <output>/01_qwen/generate/<id>.png + <id>.json
         <output>/01_qwen/widoki/<id>_przod.png, <id>_tyl.png   (tryb „postać”: arkusz przód + tył rozcięty w najpustszej kolumnie)
         <output>/01_qwen/widoki/<id>_A.png, <id>_B.png         (tryb „moduł”: arkusz z manifestu cięty w połowie szerokości)
         <output>/01_qwen/edit/<id>.png     + <id>.json
         <output>/01_qwen/tyl/<id>.png      + <id>.json
Usługa Qwen (osobny skrypt, ścieżka „qwen_usluga” w ⚙ Ścieżki) startuje jako proces-dziecko tego serwera, gdy jest potrzebna
– jej pełny log trafia do <output>/logi/qwen_usluga.log, w terminalu i UI tylko krótkie komunikaty. Jeśli na porcie już działa usługa uruchomiona przez usera, korzystamy
z niej i jej nie zatrzymujemy.
"""
import json
import os
import random
import re
import shutil
import signal
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

from PIL import Image

from . import wspolne

# wagi i venv Qwena: ścieżka „wagi_qwen” (venv w <wagi>/venv-linux), skrypt usługi: „qwen_usluga” – ustawienia ⚙ Ścieżki
PORT = 8010
ADRES = f"http://127.0.0.1:{PORT}"
ROZDZIELCZOSCI = ["768x1024", "1024x1024", "1024x768", "832x1216", "1216x832", "1344x768", "768x1344"]
KARTY_QWEN = (0, 1)          # transformer + VAE na 3090, text encoder na 3080 (tryb „dwie_karty” usługi)
PROMPT_EDIT = ("The same {name} as in image 1, recreated as a realistic 3D render: the same shapes, colors and "
               "arrangement, natural volume, soft studio lighting with gentle shading, the whole object floating "
               "isolated on a plain pure white background, ending cleanly at its base")
PROMPT_TYL = ("The same {name} 3D render as in image 1, seen from directly behind, the camera moved to the opposite "
              "side: the same parts mirrored left to right, the same lighting, the same scale and the same framing, "
              "the whole object floating isolated on a plain pure white background")

# Tryb „dwa widoki”: jedna generacja daje arkusz z przodem (lewa połowa) i tyłem (prawa) – bez drugiego przebiegu (edit).
ARKUSZ_ROZDZIELCZOSC = "1792x1024"        # szeroki arkusz: każda połówka ~900 px szerokości (więcej pikseli na twarz)
POZA_T = ("The figure fills the whole frame: fingertips of the outstretched arms touch the left and right edges of the image, "
          "the top of the head touches the top edge and the soles touch the bottom edge, so the hands are drawn large and detailed. "
          "Close attention to the hands: each hand is open flat like a starfish, all five fingers straight and spread far apart "
          "from each other, thumb, index, middle, ring and little finger each clearly countable and separated by background, "
          "palms facing down. A character reference sheet of one person standing in a perfect T-pose: both arms stretched "
          "straight out to the sides, horizontal, level with the shoulders, forming a straight horizontal line from fingertip "
          "to fingertip; palms facing down, fingers extended and spread apart; feet planted wide apart, legs straight with a "
          "wide clear space between them; body fully upright and facing the camera straight on, symmetric. The arms are far "
          "above the hips, with large empty background visible under each arm, between the arms and the torso, and between "
          "the legs. Full body from the top of the head to the soles of the feet inside the frame. ")
_UJECIE = re.compile(r"single|three-quarter|collage|one complete subject|full-body view|entire figure|facing the viewer|"
                     r"duplicate parts|profile|facing (the )?(left|right)", re.I)


def prompt_arkusza(prompt: str, kategoria: str | None = None) -> str:
    """Arkusz przód + tył dla postaci (wybór „Postać – przód + tył” w karcie 1): reguła pozy (POZA_T) + prompt usera BEZ ZMIAN
    + układ arkusza. POZA_T i układ arkusza co do znaku jak w grafikach postaci gry (pipeline_postacie/prompty_opisane.json, 30.10). Reguła dotyczy tylko pozy, kadru i układu – bez stylu, oczu i wyglądu; styl nadaje wyłącznie prompt usera
    (autor 3.11.2026). Wcześniejsze filtrowanie zdań, podmiana oczu i usuwanie zdań z „no” – wyłączone."""
    return (POZA_T + prompt.strip() + " Reference sheet with exactly two full views of the same subject side by side, the same scale and the "
            "same size, aligned on the same baseline, the same pose in both in the same T-pose: LEFT HALF – seen from directly in "
            "front, facing the viewer; RIGHT HALF – the same subject seen from directly behind, showing its back and the back "
            "of the head. The whole subject from top to bottom inside each half, the two views clearly separated by empty "
            "background, each view complete, sharp and plain.")


def rozetnij_arkusz(plik: Path, ident: str) -> dict:
    """Arkusz -> 01_qwen/widoki/<id>_przod.png i <id>_tyl.png. Cięcie w najpustszej kolumnie tła w środkowych 30 %
    szerokości (postacie nie zawsze stoją symetrycznie). Zwraca {przod, tyl, ciecie_px}."""
    import numpy as np
    im = Image.open(plik).convert("RGB")
    a = np.asarray(im).astype(np.int16)
    h, w, _ = a.shape
    rogi = np.concatenate([a[:16, :16].reshape(-1, 3), a[:16, -16:].reshape(-1, 3), a[-16:, :16].reshape(-1, 3), a[-16:, -16:].reshape(-1, 3)])
    tlo = np.median(rogi, axis=0)
    zajete = (np.abs(a - tlo).max(axis=2) > 28).sum(axis=0).astype(float)      # piksele obiektu w każdej kolumnie
    zajete = np.convolve(zajete, np.ones(9) / 9, mode="same")
    od, do = int(w * 0.35), int(w * 0.65)
    srodek = np.arange(od, do)
    x = int(srodek[np.argmin(zajete[od:do] + np.abs(srodek - w / 2) * 1e-3)])    # remis -> bliżej środka
    kat = plik.parent.parent / "widoki"
    kat.mkdir(parents=True, exist_ok=True)
    przod, tyl = kat / f"{ident}_przod.png", kat / f"{ident}_tyl.png"
    im.crop((0, 0, x, h)).save(przod)
    im.crop((x, 0, w, h)).save(tyl)
    return {"przod": str(przod), "tyl": str(tyl), "ciecie_px": x, "obiekt_w_cieciu_px": int(round(zajete[x]))}


def _get(sciezka: str, timeout=3.0):
    try:
        with urllib.request.urlopen(ADRES + sciezka, timeout=timeout) as r:
            return json.loads(r.read())
    except (urllib.error.URLError, OSError, ValueError):
        return None


def _post(sciezka: str, dane: dict, timeout=900.0) -> dict:
    zap = urllib.request.Request(ADRES + sciezka, data=json.dumps(dane).encode(),
                                 headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(zap, timeout=timeout) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"Qwen odrzucił zapytanie (HTTP {e.code}): {e.read().decode(errors='replace')[:300]}")


class Usluga:
    """Uruchamia / zatrzymuje usługę Qwen. Zatrzymuje tylko tę, którą sama uruchomiła."""

    def __init__(self):
        self.proces: subprocess.Popen | None = None

    def stan(self) -> str:
        h = _get("/health")
        if h is None:
            return "wyłączona"
        return "gotowa" if h.get("status") == "ok" else "ładuje się"

    def nasza(self) -> bool:
        return self.proces is not None and self.proces.poll() is None

    def zajete_karty(self) -> list[str]:
        """Karty potrzebne Qwenowi zajęte przez cudze procesy (więcej niż 1 GB)."""
        problemy = []
        for k in wspolne.karty():
            if k["index"] in KARTY_QWEN:
                obce = [p for p in k["procesy"] if p["mb"] > 1024 and not (self.nasza() and p["nazwa"] == wspolne.sc("qwen_usluga").name)
                        and p["nazwa"] not in wspolne.PODGLADY]
                if obce:
                    problemy.append(f"RTX {k['nazwa']}: " + ", ".join(f"{p['nazwa']} ({p['mb']} MB)" for p in obce))
        return problemy

    def uruchom(self, log) -> None:
        if self.stan() == "gotowa":
            return
        if self.stan() == "wyłączona":
            problemy = self.zajete_karty()
            if problemy:
                raise RuntimeError("Karty potrzebne Qwenowi są zajęte – zwolnij je i uruchom ponownie: " + "; ".join(problemy))
            log("Uruchamiam usługę Qwen-Image 2.1 (ładowanie wag do kilku minut)…")
            # usługa żyje dłużej niż jedno zadanie – własny katalog tymczasowy (sprzątany przy zatrzymaniu)
            tmp = wspolne.TMP / "qwen"
            tmp.mkdir(parents=True, exist_ok=True)
            env = {**os.environ, "QWEN_MODEL_DIR": str(wspolne.sc("wagi_qwen")), "QWEN_PORT": str(PORT), "QWEN_IDLE_MIN": "30",
                   "TMPDIR": str(tmp), "TEMP": str(tmp), "TMP": str(tmp)}
            LOG = wspolne.log_plik("qwen_usluga")
            log(f"pełny log usługi Qwen: {LOG}")
            with open(LOG, "ab") as plik_logu:          # usługa loguje każde zapytanie – do pliku, nie do terminala
                self.proces = subprocess.Popen([str(wspolne.sc("wagi_qwen") / "venv-linux/bin/python"), "-u", str(wspolne.sc("qwen_usluga"))], cwd=str(wspolne.sc("wagi_qwen")), env=env, start_new_session=True,
                                               stdout=plik_logu, stderr=subprocess.STDOUT)
        start = time.monotonic()
        while time.monotonic() - start < 900:
            if self.stan() == "gotowa":
                log(f"Qwen gotowy po {time.monotonic() - start:.0f} s")
                return
            if self.proces is not None and self.proces.poll() is not None:
                raise RuntimeError(f"usługa Qwen zakończyła się przy starcie (kod {self.proces.returncode}) – log w terminalu serwera")
            time.sleep(2)
        raise RuntimeError("usługa Qwen nie wstała w 15 minut")

    def zatrzymaj(self, log=print) -> None:
        if not self.nasza():
            return
        log("Zatrzymuję usługę Qwen (zwalnia karty)…")
        os.killpg(os.getpgid(self.proces.pid), signal.SIGTERM)
        try:
            self.proces.wait(45)
        except subprocess.TimeoutExpired:
            os.killpg(os.getpgid(self.proces.pid), signal.SIGKILL)
        self.proces = None
        wspolne.sprzataj_tmp("qwen")


USLUGA = Usluga()


def _rozdzielczosc(tekst: str) -> tuple[int, int]:
    w, h = (int(x) for x in tekst.lower().split("x"))
    return w, h


def _jak_oryginal(sciezka: str) -> tuple[int, int]:
    """Rozdzielczość obrazu dopasowana do wymagań usługi (512–1792, wielokrotność 32)."""
    w, h = Image.open(sciezka).size
    k = min(1.0, 1792 / max(w, h))
    w, h = max(512, round(w * k / 32) * 32), max(512, round(h * k / 32) * 32)
    return min(w, 1792), min(h, 1792)


def _wywolaj(prompt, w, h, kroki, cfg, seed, obrazy, katalog: Path, ident: str, meta: dict, postep) -> dict:
    """Jedno zapytanie do usługi; wynik przenoszony do <katalog>/<ident>.png + <ident>.json."""
    if seed is None or seed < 0:
        seed = random.randint(0, 2**31 - 1)
    tmp = katalog / ".tmp"
    tmp.mkdir(parents=True, exist_ok=True)
    dane = {"prompt": prompt, "width": w, "height": h, "steps": kroki, "true_cfg_scale": cfg, "seed": seed,
            "images": obrazy, "out_dir": str(tmp)}
    postep(0, kroki)
    import threading
    wynik, blad = {}, []

    def _rob():
        try:
            wynik.update(_post("/generate", dane))
        except Exception as e:            # noqa: BLE001 – przekazujemy do wątku głównego
            blad.append(e)
    t = threading.Thread(target=_rob)
    t.start()
    while t.is_alive():
        p = _get("/progress", 1.0) or {}
        if p.get("active"):
            postep(int(p.get("step") or 0), kroki)
        t.join(1.5)
    if blad:
        raise blad[0]
    plik = katalog / f"{ident}.png"
    shutil.move(wynik["path"], plik)
    shutil.rmtree(tmp, ignore_errors=True)          # bez śmieci w folderze wyników
    zapis = {**meta, "id": ident, "plik": plik.name, "prompt": prompt, "rozdzielczosc": f"{w}x{h}", "kroki": kroki,
             "cfg": cfg, "seed": wynik.get("seed", seed), "obrazy_ref": obrazy, "czas_s": wynik.get("seconds"),
             "utworzono": time.strftime("%Y-%m-%d %H:%M:%S"), "ocena": None}
    wspolne.zapisz_json(katalog / f"{ident}.json", zapis)
    return zapis


def rozetnij_w_polowie(plik: Path, ident: str) -> dict:
    """Arkusz modułu (np. 1536×1024: lewy | prawy widok) -> 01_qwen/widoki/<id>_A.png (lewy) i <id>_B.png (prawy),
    cięcie w pikselu szerokość/2 (768). Klucze przod/tyl jak w trybie postaci – karta 2 bierze parę bez zmian."""
    im = Image.open(plik).convert("RGB")
    w, h = im.size
    x = w // 2
    kat = plik.parent.parent / "widoki"
    kat.mkdir(parents=True, exist_ok=True)
    a, b = kat / f"{ident}_A.png", kat / f"{ident}_B.png"
    im.crop((0, 0, x, h)).save(a)
    im.crop((x, 0, w, h)).save(b)
    return {"przod": str(a), "tyl": str(b), "ciecie_px": x, "obiekt_w_cieciu_px": 0}


def _zapisz_polowki(katalog: Path, zapis: dict, log) -> None:
    """Arkusz modułu -> pliki A/B, ścieżki dopisane do <id>.json."""
    widoki = rozetnij_w_polowie(katalog / zapis["plik"], zapis["id"])
    zapis["widoki"] = widoki
    wspolne.zapisz_json(katalog / f"{zapis['id']}.json", zapis)
    log(f"   rozcięto na A i B (kolumna {widoki['ciecie_px']} px)")


def _zapisz_widoki(katalog: Path, zapis: dict, log) -> None:
    """Arkusz dwóch widoków -> pliki przód/tył, ścieżki dopisane do <id>.json."""
    widoki = rozetnij_arkusz(katalog / zapis["plik"], zapis["id"])
    zapis["widoki"] = widoki
    wspolne.zapisz_json(katalog / f"{zapis['id']}.json", zapis)
    log(f"   rozcięto na przód i tył (kolumna {widoki['ciecie_px']} px"
        + (f", UWAGA: obiekt w miejscu cięcia ({widoki['obiekt_w_cieciu_px']} px)" if widoki["obiekt_w_cieciu_px"] > 20 else "") + ")")


def generuj(zadania: list[dict], ustawienia: dict, log, postep) -> None:
    """zadania: [{id?, prompt, resolution?, category?, manifest?}] – pojedynczy obraz to lista z jednym elementem.
    ustawienia.dwa_widoki (wybór usera w UI, domyślnie nie): arkusz przód + tył dla postaci, rozcięty na dwa obrazy dla karty 2.
    ustawienia.modul (wybór usera w UI): prompt i rozdzielczość z manifestu bez zmian, arkusz cięty w połowie na A i B."""
    out = wspolne.output()
    katalog = out / "01_qwen" / "generate"
    modul = bool(ustawienia.get("modul", False))
    dwa = bool(ustawienia.get("dwa_widoki", False)) and not modul
    USLUGA.uruchom(log)
    for i, z in enumerate(zadania, 1):
        ident = wspolne.wolne_id(katalog, wspolne.slug(z.get("id") or time.strftime("obraz_%Y%m%d_%H%M%S")))
        prompt = prompt_arkusza(z["prompt"], z.get("category")) if dwa else z["prompt"]
        w, h = _rozdzielczosc(ARKUSZ_ROZDZIELCZOSC if dwa else (z.get("resolution") or ustawienia["rozdzielczosc"]))
        log(f"[{i}/{len(zadania)}] generuję {ident} ({w}x{h}{', przód + tył' if dwa else ', moduł A | B' if modul else ''})")
        zapis = _wywolaj(prompt, w, h, ustawienia["kroki"], ustawienia["cfg"], ustawienia.get("seed"), [], katalog, ident,
                         {"rodzaj": "generate", "manifest_id": z.get("id"), "kategoria": z.get("category"),
                          "manifest": z.get("manifest") or {}, "dwa_widoki": dwa, "modul": modul, "prompt_manifestu": z["prompt"]},
                         lambda s, n: postep(i, len(zadania), ident, s, n))
        if dwa:
            _zapisz_widoki(katalog, zapis, log)
        elif modul:
            _zapisz_polowki(katalog, zapis, log)
        log(f"[{i}/{len(zadania)}] gotowe: {ident}")


def edytuj(wejscia: list[dict], ustawienia: dict, log, postep) -> None:
    """wejscia: [{sciezka, id?}] – grafika -> render 3D (+ opcjonalnie widok z tyłu z referencją renderu)."""
    out = wspolne.output()
    k_edit, k_tyl = out / "01_qwen" / "edit", out / "01_qwen" / "tyl"
    USLUGA.uruchom(log)
    for i, wej in enumerate(wejscia, 1):
        src = wej["sciezka"]
        ident = wspolne.wolne_id(k_edit, wspolne.slug(wej.get("id") or Path(src).stem))
        nazwa = wej.get("nazwa") or wspolne.nazwa_z_pliku(src)
        if ustawienia["rozdzielczosc"] == "jak oryginał":
            w, h = _jak_oryginal(src)
        else:
            w, h = _rozdzielczosc(ustawienia["rozdzielczosc"])
        log(f"[{i}/{len(wejscia)}] render 3D: {ident} ← {Path(src).name}")
        zapis = _wywolaj(ustawienia["prompt"].replace("{name}", nazwa), w, h, ustawienia["kroki"], ustawienia["cfg"],
                         ustawienia.get("seed"), [src], k_edit, ident,
                         {"rodzaj": "edit", "zrodlo": src, "nazwa": nazwa},
                         lambda s, n: postep(i, len(wejscia), ident, s, n))
        if ustawienia.get("tyl"):
            log(f"[{i}/{len(wejscia)}] widok z tyłu: {ident}")
            _wywolaj(ustawienia["prompt_tyl"].replace("{name}", nazwa), w, h, ustawienia["kroki"], ustawienia["cfg"],
                     ustawienia.get("seed"), [str(k_edit / zapis["plik"])], k_tyl, ident,
                     {"rodzaj": "tyl", "zrodlo": str(k_edit / zapis["plik"]), "nazwa": nazwa},
                     lambda s, n: postep(i, len(wejscia), ident + " (tył)", s, n))
        log(f"[{i}/{len(wejscia)}] gotowe: {ident}")


def powtorz(rodzaj: str, ident: str, log, postep) -> None:
    """Ten sam wynik jeszcze raz, z tymi samymi ustawieniami i nowym seedem (nadpisuje)."""
    katalog = wspolne.output() / "01_qwen" / rodzaj
    d = wspolne.czytaj_json(katalog / f"{ident}.json")
    if not d:
        raise RuntimeError(f"brak wyniku {rodzaj}/{ident}")
    USLUGA.uruchom(log)
    w, h = _rozdzielczosc(d["rozdzielczosc"])
    meta = {k: d.get(k) for k in ("rodzaj", "manifest_id", "kategoria", "manifest", "zrodlo", "nazwa", "dwa_widoki",
                                  "modul", "prompt_manifestu")}
    log(f"powtarzam {rodzaj}/{ident} z nowym seedem")
    zapis = _wywolaj(d["prompt"], w, h, d["kroki"], d["cfg"], None, d.get("obrazy_ref") or [], katalog, ident, meta,
                     lambda s, n: postep(1, 1, ident, s, n))
    if d.get("dwa_widoki"):
        _zapisz_widoki(katalog, zapis, log)
    elif d.get("modul"):
        _zapisz_polowki(katalog, zapis, log)


def wyniki() -> dict:
    out = wspolne.output()
    if out is None:
        return {"generate": [], "edit": []}
    k = out / "01_qwen"

    def lista(rodzaj):
        r = []
        for j in sorted((k / rodzaj).glob("*.json"), key=lambda p: p.stat().st_mtime):
            d = wspolne.czytaj_json(j)
            d["sciezka"] = str(k / rodzaj / d.get("plik", ""))
            r.append(d)
        return r
    gen, edit = lista("generate"), lista("edit")
    tyly = {d["id"]: d for d in lista("tyl")}
    for e in edit:
        if e["id"] in tyly:
            e["tyl"] = tyly[e["id"]]
    przerobione = {e.get("zrodlo") for e in edit}
    gotowe_a = [g for g in gen if g.get("ocena") == "zaakceptowany" and g["sciezka"] not in przerobione]
    return {"generate": gen, "edit": edit, "gotowe_z_a": gotowe_a}


def czytaj_manifest(sciezka: str) -> list[dict]:
    """Nasz format manifestu: {"assets": [{id, category, resolution, prompt, + opcjonalnie wymiar, origin, szkielet,
    dwustronny, tris, tex, glowa}]}. Dodatkowe pola idą dalej jako `manifest` (nadpisują preset kategorii)."""
    d = json.loads(Path(sciezka).read_text())
    assets = d.get("assets") if isinstance(d, dict) else None
    if not isinstance(assets, list):
        raise ValueError("manifest musi mieć listę „assets” (format jak crusader-demo.json)")
    return [{"id": a.get("id", f"asset_{i}"), "category": a.get("category", ""), "resolution": a.get("resolution", ""),
             "prompt": a.get("prompt", ""),
             "manifest": {k: a[k] for k in wspolne.POLA_MANIFESTU if a.get(k) not in (None, "")}}
            for i, a in enumerate(assets) if a.get("prompt")]
