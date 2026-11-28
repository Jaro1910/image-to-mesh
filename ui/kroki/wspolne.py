"""Wspólne dla wszystkich kart: folder output, struktura kroków, pickery (zenity), karty GPU, oceny, presety kategorii."""
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import sciezki  # noqa: E402  – ścieżki programu (configs/sciezki.json, UI: ⚙ Ścieżki)

UI = Path(__file__).resolve().parent.parent
USTAWIENIA = UI / "ustawienia.json"
KROKI = ["01_qwen/generate", "01_qwen/edit", "01_qwen/tyl", "02_model3d", "03_clean",
         "04_szkielet", "05_tekstury", "06_animacja", "06_animacja/ruchy", "07_eksport"]
STRUKTURA = ["01_qwen/widoki", "postacie_zatwierdzone", "zaakceptowane", "zatwierdzone", "05_tekstury/4widoki", "05_tekstury/4w_tekstury",
             "05_tekstury/korekty", "logi"]                  # foldery procesu postaci (3.11.2026) – zakładane przy wyborze output
PRESETY = UI / "presety.json"
POLA_MANIFESTU = ("wymiar", "origin", "szkielet", "dwustronny", "tris", "tex", "glowa")   # dodatkowe pola assetu
CODE = sciezki.CODE


def sc(klucz: str) -> Path:
    """Ścieżka z ustawień (zawsze aktualna – zmiana w UI działa bez restartu serwera); brak -> RuntimeError z podpowiedzią."""
    return sciezki.sciezka(klucz, wymagana=True)


def __getattr__(nazwa: str):                     # wspolne.BLENDER / TMP / TRITON_CACHE – liczone przy każdym użyciu
    k = {"BLENDER": "blender", "TMP": "tmp", "TRITON_CACHE": "triton_cache"}.get(nazwa)
    if k is None:
        raise AttributeError(nazwa)
    return sc(k)
ROZSZERZENIA = {
    "obrazy": ["png", "jpg", "jpeg", "webp"],
    "modele": ["glb", "gltf", "fbx", "obj"],
    "manifest": ["json"],
}


# ---------- folder output ----------
def ustawienia() -> dict:
    try:
        return json.loads(USTAWIENIA.read_text())
    except (OSError, ValueError):
        return {}


def zapisz_ustawienia(**zmiany) -> None:
    u = ustawienia()
    u.update(zmiany)
    USTAWIENIA.write_text(json.dumps(u, indent=2, ensure_ascii=False))


def output() -> Path | None:
    o = ustawienia().get("output")
    return Path(o) if o and Path(o).is_dir() else None


def ustaw_output(sciezka: str) -> Path:
    root = Path(sciezka).resolve()
    for k in KROKI + STRUKTURA:
        (root / k).mkdir(parents=True, exist_ok=True)
    zapisz_ustawienia(output=str(root))
    return root


# ---------- presety per kategoria (ui/presety.json) ----------
def presety() -> dict:
    try:
        return {k: v for k, v in json.loads(PRESETY.read_text()).items() if not k.startswith("_")}
    except (OSError, ValueError):
        return {}


def preset(kategoria: str | None) -> dict:
    return presety().get((kategoria or "").strip().lower(), {})


def pola_assetu(element: dict) -> dict:
    """Pola niosące kategorię i manifest przez kolejne kroki (zapis w raportach 02/03/04 i w elementach zadań)."""
    return {k: element.get(k) for k in ("kategoria", "manifest_id", "manifest") if element.get(k) is not None}


def wartosc(nazwa: str, element: dict | None = None, ui: dict | None = None, domyslna=None, przy_modelu: str | None = None):
    """Ustawienie dla jednego elementu. Kolejność uzgodniona: pole przy modelu > jawny wybór w UI > manifest > preset
    > domyślna. „auto”, None i "" znaczą „nie wybrano”. Zwraca (wartość, skąd)."""
    e = element or {}
    zrodla = [(e.get(przy_modelu or nazwa), "model"), ((ui or {}).get(nazwa), "ui"),
              ((e.get("manifest") or {}).get(nazwa), "manifest"), (preset(e.get("kategoria")).get(nazwa), "preset")]
    for v, skad in zrodla:
        if v not in (None, "", "auto"):
            return v, skad
    return domyslna, "domyślne"


# ---------- pickery: systemowe okna wyboru (zenity) ----------
def _zenity(args: list[str]) -> list[str]:
    try:
        r = subprocess.run(["zenity", "--file-selection", *args], capture_output=True, text=True, timeout=600)
    except subprocess.TimeoutExpired:
        return []
    if r.returncode != 0:            # anulowano
        return []
    return [p for p in r.stdout.strip().split("|") if p]


def wybierz_folder(tytul: str) -> str | None:
    w = _zenity(["--directory", f"--title={tytul}"])
    return w[0] if w else None


def wybierz_pliki(rodzaj: str, tytul: str, wiele: bool = True) -> list[str]:
    roz = ROZSZERZENIA[rodzaj]
    filtr = " ".join(f"*.{e} *.{e.upper()}" for e in roz)
    args = [f"--title={tytul}", f"--file-filter={rodzaj} | {filtr}"]
    if wiele:
        args += ["--multiple", "--separator=|"]
    return _zenity(args)


def pliki_z_folderu(folder: str, rodzaj: str) -> list[str]:
    roz = {"." + e for e in ROZSZERZENIA[rodzaj]}
    return sorted(str(p) for p in Path(folder).iterdir() if p.is_file() and p.suffix.lower() in roz)


# ---------- karty GPU ----------
KARTY_NAZWY = {0: "RTX 3090", 1: "RTX 3080", 2: "RTX 3060"}
KARTY_DOMYSLNE = {"model3d": [0, 1, 2], "szkielet": [0, 1, 2], "tekstury": [0, 1, 2], "animacja": [0], "qwen": [0, 1]}


def tory_gpu(karty) -> tuple:
    return tuple(f"gpu{int(k)}" for k in karty)


def podziel_na_karty(elementy: list, karty: list) -> dict:
    """Partia -> {karta: [elementy]} po kolei (round robin); karty bez elementów pomijane."""
    karty = [int(k) for k in karty] or [0]
    podzial = {k: [] for k in karty}
    for i, e in enumerate(elementy):
        podzial[karty[i % len(karty)]].append(e)
    return {k: v for k, v in podzial.items() if v}

def _nazwa_procesu(pid: str) -> str:
    try:
        cmd = Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")
        cmd = [c.decode(errors="replace") for c in cmd if c]
    except OSError:
        return "?"
    for c in cmd[1:]:                    # dla pythona pokaż nazwę skryptu
        if c.endswith(".py"):
            return Path(c).name
    return Path(cmd[0]).name if cmd else "?"


def karty() -> list[dict]:
    try:
        g = subprocess.run(["nvidia-smi", "--query-gpu=index,uuid,name,memory.used,memory.total",
                            "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=10).stdout
        a = subprocess.run(["nvidia-smi", "--query-compute-apps=gpu_uuid,pid,used_memory",
                            "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.TimeoutExpired):
        return []
    procesy: dict[str, list] = {}
    for linia in a.strip().splitlines():
        uuid, pid, mem = [x.strip() for x in linia.split(",")]
        procesy.setdefault(uuid, []).append({"pid": int(pid), "nazwa": _nazwa_procesu(pid), "mb": int(mem)})
    wynik = []
    for linia in g.strip().splitlines():
        idx, uuid, nazwa, uzyte, razem = [x.strip() for x in linia.split(",")]
        wynik.append({"index": int(idx), "nazwa": nazwa.replace("NVIDIA GeForce ", ""), "uzyte_mb": int(uzyte),
                      "razem_mb": int(razem), "procesy": procesy.get(uuid, [])})
    return wynik


# ---------- wyniki i oceny (plik .json obok każdego wyniku) ----------
def slug(tekst: str) -> str:
    import unicodedata
    tekst = unicodedata.normalize("NFKD", tekst.lower().replace("ł", "l")).encode("ascii", "ignore").decode()   # ą -> a
    return re.sub(r"[^a-z0-9]+", "_", tekst).strip("_") or "obiekt"


def nazwa_z_pliku(sciezka: str) -> str:
    """'002_Achillea_millefolium_Bloodwort.png' -> 'Achillea millefolium Bloodwort' (do {name} w promptach)."""
    s = re.sub(r"^\d+[_\- ]*", "", Path(sciezka).stem)
    return re.sub(r"[_\-]+", " ", s).strip() or Path(sciezka).stem


def wolne_id(katalog: Path, baza: str) -> str:
    ident, n = baza, 2
    while (katalog / f"{ident}.json").exists():
        ident, n = f"{baza}_{n}", n + 1
    return ident


def czytaj_json(p: Path) -> dict:
    try:
        return json.loads(p.read_text())
    except (OSError, ValueError):
        return {}


def zapisz_json(p: Path, dane: dict) -> None:
    p.write_text(json.dumps(dane, indent=2, ensure_ascii=False))


def ocen(plik_json: Path, ocena: str | None) -> dict:
    d = czytaj_json(plik_json)
    d["ocena"] = ocena
    d["oceniono"] = time.strftime("%Y-%m-%d %H:%M:%S")
    zapisz_json(plik_json, d)
    return d


def dozwolony(sciezka: str, dodatkowe: set[str]) -> bool:
    """Serwujemy tylko pliki z folderu output i te wybrane przez usera w pickerach."""
    p = os.path.realpath(sciezka)
    o = output()
    if o and p.startswith(os.path.realpath(o) + os.sep):
        return True
    return p in dodatkowe


PODGLADY = ("podglad_glb.py", "odtworz.py", "pokaz_ruch.py", "blender")   # okna podglądu Blendera – nie blokują kart


def obce_na_karcie(index: int, wlasne: tuple[str, ...] = ()) -> list[str]:
    """Procesy (>1 GB) na karcie, które nie są nasze – do komunikatu „karta zajęta”."""
    for k in karty():
        if k["index"] == index:
            return [f"{p['nazwa']} ({p['mb']} MB)" for p in k["procesy"] if p["mb"] > 1024 and p["nazwa"] not in wlasne + PODGLADY]
    return []


def blender_okno(*argumenty: str) -> None:
    """Okno Blendera na pulpicie usera (podgląd) – osobny proces, nie blokuje serwera."""
    # --factory-startup: okno podglądu nie dopisuje się do listy ostatnich plików ani konfiguracji Blendera usera
    tmp = sc("tmp") / "podglad"
    tmp.mkdir(parents=True, exist_ok=True)
    env = {**os.environ, "TMPDIR": str(tmp), "TEMP": str(tmp), "TMP": str(tmp)}
    subprocess.Popen([str(sc("blender")), "--factory-startup", *argumenty], stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, start_new_session=True, env=env)


_okno_paczki = None


def podglad_paczka(elementy: list[dict], odstep_m: float = 1.9, ukryj_szkielet: bool = True, odtwarzaj: bool = True) -> None:
    """Paczka w jednym oknie Blendera, w rzędzie z ID (scripts/proces/podglad_paczka.py). Poprzednie okno paczki jest
    zamykane (jedno okno podglądu naraz). elementy: [{plik, etykieta, wzrost_m?, size_cm?}]."""
    global _okno_paczki
    tmp = sc("tmp") / "podglad"
    tmp.mkdir(parents=True, exist_ok=True)
    plik = tmp / f"paczka_{int(time.time() * 1000)}.json"
    plik.write_text(json.dumps({"elementy": elementy, "odstep_m": odstep_m, "ukryj_szkielet": ukryj_szkielet, "odtwarzaj": odtwarzaj}, ensure_ascii=False))
    if _okno_paczki is not None and _okno_paczki.poll() is None:
        _okno_paczki.terminate()
    env = {**os.environ, "TMPDIR": str(tmp), "TEMP": str(tmp), "TMP": str(tmp)}
    _okno_paczki = subprocess.Popen([str(sc("blender")), "--factory-startup", "--python", str(CODE / "scripts/proces/podglad_paczka.py"), "--", str(plik)],
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True, env=env)


def podglad_blender(pliki: list[str], blend: Path) -> None:
    """Podgląd ruchu: scena budowana bez okna do <blend>, potem okno Blendera otwiera ten plik od razu z odtwarzaniem
    (Blender z plikiem w komendzie nie pokazuje ekranu startowego, który przykrywał podgląd)."""
    blend.parent.mkdir(parents=True, exist_ok=True)
    w = subprocess.run([str(sc("blender")), "--background", "--factory-startup", "--python",
                        str(CODE / "scripts/blender/pokaz_ruch.py"), "--", *pliki, str(blend)],
                       capture_output=True, text=True, timeout=300, env=env_narzedzi())
    if w.returncode != 0 or not blend.exists():
        raise RuntimeError("nie udało się zbudować sceny podglądu: " + (w.stderr or w.stdout)[-300:])
    blender_okno(str(blend), "--python", str(CODE / "scripts/blender/odtworz.py"))


def usun_wynik(krok: str, ident: str) -> list[str]:
    """Odrzucony wynik znika: <krok>/<id>.* (obraz, BVH, json) i folder <krok>/<id>/. Dla Qwen edit także jego tył.
    Zwraca listę usuniętych ścieżek (do logu)."""
    import shutil
    out = output()
    if out is None or krok not in KROKI:
        return []
    usuniete = []
    katalogi = [out / krok] + ([out / "01_qwen/tyl"] if krok == "01_qwen/edit" else [])
    for kat in katalogi:
        for p in list(kat.glob(f"{ident}.*")):
            p.unlink(missing_ok=True)
            usuniete.append(str(p))
        if (kat / ident).is_dir():
            shutil.rmtree(kat / ident)
            usuniete.append(str(kat / ident))
        podglad = kat / ".podglad" / f"{ident}.blend"
        if podglad.exists():
            podglad.unlink()
    if krok == "05_tekstury":                        # tekstura z 4 widoków: znika wynik, profile Qwena zostają (drogie)
        for p in [out / krok / "4widoki" / ident / n for n in (f"{ident}_tekstura.glb", f"{ident}_tekstura_4k.png", "podglad.png")]:
            if p.exists():
                p.unlink()
                usuniete.append(str(p))
    return usuniete


# ---------- wszystko, co produkują narzędzia, zostaje w folderze output ----------


def log_plik(nazwa: str) -> Path:
    """Log zadania w <output>/logi/<nazwa>.log (nie w katalogu programu)."""
    p = output() / "logi" / f"{nazwa}.log"
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


# Krótka, stała ścieżka: gniazda komunikacyjne (np. SkinTokens/PyTorch) mają w Linuksie limit 108 znaków ścieżki,
# a <output>/.tmp/... potrafi go przekroczyć. Katalog jest usuwany w całości po każdym zadaniu – nic nie zostaje.
# (folder: ścieżka „tmp” w ustawieniach, domyślnie /tmp/pipeline3d)


def tmp_zadania() -> Path:
    p = sc("tmp") / "zadanie"
    p.mkdir(parents=True, exist_ok=True)
    return p


def sprzataj_tmp(*czesci: str) -> None:
    """Po każdym zadaniu: pliki tymczasowe narzędzi (PyTorch, SkinTokens, Kimodo, Blender) znikają."""
    import shutil
    for c in czesci or ("zadanie",):
        shutil.rmtree(sc("tmp") / c, ignore_errors=True)


def na_zywo(cmd: list, log, plik_logu: Path, filtr=None, na_linie=None, cwd=None, env=None) -> tuple[int, str]:
    """Uruchamia narzędzie i przekazuje do logu UI na bieżąco każdą linię wyjścia, która przejdzie filtr (domyślnie wszystkie
    niepuste); na_linie(linia) – np. przesuwanie paska postępu. stderr -> plik_logu. Zwraca (kod, całe wyjście)."""
    plik_logu.parent.mkdir(parents=True, exist_ok=True)
    wyj = []
    with open(plik_logu, "ab") as pl:
        p = subprocess.Popen([str(c) for c in cmd], stdout=subprocess.PIPE, stderr=pl, text=True, bufsize=1, cwd=cwd, env=env or env_narzedzi())
        for l in p.stdout:
            l = l.rstrip(); wyj.append(l)
            if l and (filtr is None or filtr(l)):
                log(l[:220])
            if na_linie:
                na_linie(l)
        p.wait()
    return p.returncode, "\n".join(wyj)


def env_narzedzi(**dodatkowe) -> dict:
    """Środowisko procesów-narzędzi: pliki tymczasowe w <output>/.tmp, cache Triton przy projekcie."""
    tmp = str(tmp_zadania())
    triton = sc("triton_cache"); triton.mkdir(parents=True, exist_ok=True)
    out = output()                                   # skrypty procesu czytają folder output z PIPELINE_OUT (nie na sztywno)
    return {**os.environ, "TMPDIR": tmp, "TEMP": tmp, "TMP": tmp, "TRITON_CACHE_DIR": str(triton),
            **({"PIPELINE_OUT": str(out)} if out else {}), **{k: str(v) for k, v in dodatkowe.items()}}
