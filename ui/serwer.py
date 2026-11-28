"""Serwer UI pipeline'u 3D (FastAPI). Zakładki = kroki, każdy krok niezależny (spec: pipeline_3d_lokalny.md).

Uruchomienie w swoim terminalu (widać log wszystkich zadań):
    envs/trellis2/bin/python ui/serwer.py          (z katalogu programu)
Adres: http://127.0.0.1:8111
"""
import atexit
import subprocess
import sys
from pathlib import Path

import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

sys.path.insert(0, str(Path(__file__).resolve().parent))
from kroki import grafiki, przygotowanie, postacie, unreal, animacja, clean, eksport, model3d, qwen, szkielet, tekstury, tlo2d, wspolne, zadania  # noqa: E402

UI = Path(__file__).resolve().parent
app = FastAPI(title="Pipeline 3D")
WYBRANE: set[str] = set()          # pliki spoza output wybrane w pickerach – tylko je wolno serwować


# ---------- wspólne ----------
@app.get("/")
def index():
    return FileResponse(UI / "static" / "index.html")


@app.get("/api/stan")
def stan(log_od: int = 0):
    o = wspolne.output()
    return {"output": str(o) if o else None, "karty": wspolne.karty(), "qwen": qwen.USLUGA.stan(),
            "zadania": zadania.stan(log_od), "karty_nazwy": wspolne.KARTY_NAZWY, "karty_domyslne": wspolne.KARTY_DOMYSLNE}


@app.post("/api/output/wybierz")
def output_wybierz():
    f = wspolne.wybierz_folder("Wybierz folder output pipeline'u 3D")
    if not f:
        return {"anulowano": True}
    return {"output": str(wspolne.ustaw_output(f))}


class Wybor(BaseModel):
    rodzaj: str              # obrazy | modele | manifest
    folder: bool = False
    jeden: bool = False      # okno wyboru jednego pliku (np. „dodaj tył…”)


@app.post("/api/wybierz")
def wybierz(w: Wybor):
    if w.rodzaj not in wspolne.ROZSZERZENIA:
        raise HTTPException(400, "nieznany rodzaj")
    if w.folder:
        f = wspolne.wybierz_folder(f"Wybierz folder ({w.rodzaj})")
        sciezki = wspolne.pliki_z_folderu(f, w.rodzaj) if f else []
    else:
        sciezki = wspolne.wybierz_pliki(w.rodzaj, f"Wybierz pliki ({w.rodzaj})", wiele=w.rodzaj != "manifest" and not w.jeden)
    WYBRANE.update(str(Path(s).resolve()) for s in sciezki)
    return {"sciezki": sciezki}


@app.get("/api/plik")
def plik(p: str):
    if not wspolne.dozwolony(p, WYBRANE) or not Path(p).is_file():
        raise HTTPException(404)
    return FileResponse(p)


class Ocena(BaseModel):
    krok: str                # np. "01_qwen/generate"
    id: str
    ocena: str | None        # zaakceptowany | odrzucony | None


@app.post("/api/ocena")
def ocena(o: Ocena):
    out = wspolne.output()
    if out is None or o.krok not in wspolne.KROKI:
        raise HTTPException(400)
    j = out / o.krok / f"{o.id}.json"
    if not j.exists():
        raise HTTPException(404)
    if o.ocena == "odrzucony":                       # odrzucony = usunięty z listy i z dysku
        usuniete = wspolne.usun_wynik(o.krok, o.id)
        zadania.log(f"odrzucono i usunięto: {o.krok}/{o.id} ({len(usuniete)} plików/folderów)")
        return {"usunieto": True}
    wynik = wspolne.ocen(j, o.ocena)
    if o.krok == "02_model3d" and o.ocena == "zaakceptowany":          # bryła przyjęta -> clean sam (procesor, kilka sekund)
        el = [g for g in clean.gotowe_z_2() if g["id"] == o.id]
        if el:
            zadania.dodaj(f"Clean mesh {o.id}", clean.uruchom, el, {"wysokosc": None, "tris": None, "tex": None, "dwustronny": None,
                          "formaty": ["glb", "fbx"], "glowa": False}, tory=("cpu",))
    return wynik


def _wymagaj_output():
    if wspolne.output() is None:
        raise HTTPException(400, "najpierw wybierz folder output")


# ---------- karta 1: Qwen-Image 2.1 ----------
@app.get("/api/qwen/wyniki")
def qwen_wyniki():
    return qwen.wyniki()


@app.get("/api/qwen/ustawienia")
def qwen_ustawienia():
    return {"rozdzielczosci": qwen.ROZDZIELCZOSCI, "prompt_edit": qwen.PROMPT_EDIT, "prompt_tyl": qwen.PROMPT_TYL}


class Manifest(BaseModel):
    sciezka: str


@app.post("/api/qwen/manifest")
def qwen_manifest(m: Manifest):
    try:
        return {"assets": qwen.czytaj_manifest(m.sciezka)}
    except (OSError, ValueError) as e:
        raise HTTPException(400, f"nie mogę wczytać manifestu: {e}")


class UstawieniaQwen(BaseModel):
    kroki: int = 20
    rozdzielczosc: str = "768x1024"
    cfg: float = 4.0
    seed: int | None = 42


class Generuj(UstawieniaQwen):
    zadania: list[dict]      # [{id?, prompt, resolution?, category?, manifest?}]
    dwa_widoki: bool = False  # wybór usera w UI: postać = arkusz przód + tył (rozcięty), inaczej jeden obraz z promptu manifestu
    modul: bool = False       # wybór usera w UI: moduł = arkusz z manifestu (np. 1536×1024) cięty w połowie na A i B


@app.post("/api/qwen/generuj")
def qwen_generuj(g: Generuj):
    _wymagaj_output()
    zad = [z for z in g.zadania if (z.get("prompt") or "").strip()]
    if not zad:
        raise HTTPException(400, "brak promptu")
    zadania.dodaj(f"Qwen generowanie ({len(zad)})", qwen.generuj, zad, g.model_dump(exclude={"zadania"}), tory=("gpu0", "gpu1"))
    return {"ok": True}


class Edytuj(UstawieniaQwen):
    wejscia: list[dict]      # [{sciezka, id?}]
    prompt: str
    tyl: bool = False
    prompt_tyl: str = ""
    rozdzielczosc: str = "jak oryginał"


@app.post("/api/qwen/edytuj")
def qwen_edytuj(e: Edytuj):
    _wymagaj_output()
    if not e.wejscia:
        raise HTTPException(400, "nie zaznaczono obrazów")
    zadania.dodaj(f"Qwen edit ({len(e.wejscia)}{' + tył' if e.tyl else ''})", qwen.edytuj, e.wejscia,
                  e.model_dump(exclude={"wejscia"}), tory=("gpu0", "gpu1"))
    return {"ok": True}


class Powtorz(BaseModel):
    rodzaj: str              # generate | edit | tyl
    id: str


@app.post("/api/qwen/powtorz")
def qwen_powtorz(p: Powtorz):
    _wymagaj_output()
    zadania.dodaj(f"Qwen powtórz {p.rodzaj}/{p.id}", qwen.powtorz, p.rodzaj, p.id, tory=("gpu0", "gpu1"))
    return {"ok": True}


@app.post("/api/qwen/zatrzymaj")
def qwen_zatrzymaj():
    qwen.USLUGA.zatrzymaj(zadania.log)
    return {"qwen": qwen.USLUGA.stan()}


# ---------- karta 2: Modelowanie 3D ----------
@app.get("/api/model3d/ustawienia")
def model3d_ustawienia():
    return {"typy": model3d.TYPY, "tris": model3d.TRIS, "tekstury": model3d.TEKSTURY, "presety": wspolne.presety()}


@app.get("/api/model3d/wyniki")
def model3d_wyniki():
    if wspolne.output() is None:
        return {"wyniki": [], "gotowe": []}
    return {"wyniki": model3d.wyniki(), "gotowe": model3d.gotowe_z_1()}


class Model3d(BaseModel):
    elementy: list[dict]     # [{obraz, tyl?, id?, kategoria?, manifest_id?, manifest?, glowa?}]
    typ: str = "1536_cascade"
    seed: int | None = 42
    tris: int | None = None  # None = wg manifestu / presetu kategorii (docelowa siatka – eksport TRELLIS)
    tex: int | None = None   # None = wg manifestu / presetu kategorii
    gpu: list[int] = [0, 1, 2]
    tyl: str = "użyj"        # użyj | nie
    wideo: bool = True
    glowa: bool = False      # drugi przebieg TRELLIS na samą głowę (postacie ludzkie)
    postacie: list[str] = []  # ID z postacie_zatwierdzone/ (grafiki przód + tył)
    seedy: list[int] = []    # kilka seedów naraz -> <id>_s<seed>
    nadpisz: bool = False    # nowa bryła w miejscu starej (stara odłożona jako mesh_stara_<czas>.glb)
    ponawiaj_oom: bool = True


@app.post("/api/model3d/uruchom")
def model3d_uruchom(m: Model3d):
    _wymagaj_output()
    pg = {p["id"]: p for p in model3d.postacie_grafiki()}
    el = list(m.elementy) + [pg[i] for i in m.postacie if i in pg]
    if not el:
        raise HTTPException(400, "nie zaznaczono obrazów")
    if m.typ not in model3d.TYPY:
        raise HTTPException(400, "nieznany typ")
    gpu = [g for g in m.gpu if g in (0, 1, 2)] or [0]
    zadania.dodaj(f"Modelowanie 3D ({len(el)})", model3d.uruchom_proces, el, {**m.model_dump(exclude={"elementy", "postacie"}), "gpu": gpu},
                  tory=wspolne.tory_gpu(gpu))
    return {"ok": True}


@app.get("/api/model3d/postacie")
def model3d_postacie():
    return {"postacie": model3d.postacie_grafiki() if wspolne.output() else []}


class Id(BaseModel):
    id: str


@app.post("/api/model3d/powtorz")
def model3d_powtorz(i: Id):
    _wymagaj_output()
    zadania.dodaj(f"Modelowanie 3D – powtórz {i.id}", model3d.powtorz, i.id, tory=("gpu0",))
    return {"ok": True}


class Sciezka(BaseModel):
    sciezka: str


@app.post("/api/blender")
def blender(s: Sciezka):
    if not wspolne.dozwolony(s.sciezka, WYBRANE) or not Path(s.sciezka).is_file():
        raise HTTPException(404)
    model3d.otworz_w_blenderze(s.sciezka)
    return {"ok": True}


# ---------- karta 3: Clean mesh ----------
@app.get("/api/clean/ustawienia")
def clean_ustawienia():
    return {
        "decymacja": clean.DECYMACJA,
        "tekstury": clean.TEKSTURY,
        "presety": wspolne.presety(),
    }


@app.get("/api/clean/wyniki")
def clean_wyniki():
    if wspolne.output() is None:
        return {"wyniki": [], "gotowe": []}
    return {"wyniki": clean.wyniki(), "gotowe": clean.gotowe_z_2()}


class Clean(BaseModel):
    elementy: list[dict]     # [{model, id?, wysokosc?, nadpisz?, kategoria?, manifest_id?, manifest?}]
    wysokosc: float | None = None    # None = wymiar wg manifestu / presetu kategorii (ui/presety.json)
    tris: int | None = None
    tex: int | None = None
    formaty: list[str] = ["glb", "fbx"]
    dwustronny: bool | None = None
    glowa: bool = False      # podmiana głowy (opcjonalna), gdy z kroku 2 jest mesh_glowa.glb


@app.post("/api/clean/uruchom")
def clean_uruchom(c: Clean):
    _wymagaj_output()
    if not c.elementy:
        raise HTTPException(400, "nie zaznaczono modeli")
    if not c.formaty or any(f not in ("glb", "fbx") for f in c.formaty):
        raise HTTPException(400, "wybierz format GLB i/lub FBX")
    zadania.dodaj(f"Clean mesh ({len(c.elementy)})", clean.uruchom, c.elementy, c.model_dump(exclude={"elementy"}), tory=("cpu",))
    return {"ok": True}


@app.post("/api/folder")
def folder(s: Sciezka):
    o = wspolne.output()
    if o is None or not str(Path(s.sciezka).resolve()).startswith(str(o.resolve())) or not Path(s.sciezka).is_dir():
        raise HTTPException(404)
    clean.otworz_folder(s.sciezka)
    return {"ok": True}


# ---------- karta 4: Szkielet ----------
@app.get("/api/szkielet/wyniki")
def szkielet_wyniki():
    if wspolne.output() is None:
        return {"wyniki": [], "gotowe": []}
    return {"wyniki": szkielet.wyniki(), "gotowe": szkielet.gotowe_z_3()}


class Szkielet(BaseModel):
    elementy: list[dict]     # [{model, id?, typ ('auto' = wg manifestu/presetu), nadpisz?, kategoria?, manifest?}]
    transfer: bool = True
    formaty: list[str] = ["glb", "fbx"]
    top_k: int = 5
    top_p: float = 0.95
    temperature: float = 1.0
    num_beams: int = 10
    gpu: list[int] = [0, 1, 2]
    postacie: list[str] = []      # ID z zatwierdzone/ (sklejone w 03_clean) – dokładane jako elementy typu człowiek
    instancje: int = 1            # instancji SkinTokens na kartę (każda z własnymi portami)
    do_skutku: bool = False       # powtórki z kolejnymi temperaturami aż nazwy kości się udadzą
    proces_unreal: bool = True    # po szkielecie: nazwy + kontrola -> poprawka wag (stopy, dłonie) -> test ruchu
    wagi_proc: float = 0.08
    wagi_k: float = 2.5


@app.post("/api/szkielet/uruchom")
def szkielet_uruchom(s: Szkielet):
    _wymagaj_output()
    el = list(s.elementy) + [szkielet.element_postaci(i) for i in s.postacie]
    if not el:
        raise HTTPException(400, "nie zaznaczono modeli")
    gpu = [g for g in s.gpu if g in (0, 1, 2)] or [0]
    ust = {**s.model_dump(exclude={"elementy", "postacie", "instancje"})}
    tory = [k for k in gpu for _ in range(max(1, s.instancje))]          # np. [0,0,0,1,1,1,2,2]
    grupy = [el[n::len(tory)] for n in range(len(tory))]
    for n, (k, g) in enumerate(zip(tory, grupy)):
        if not g:
            continue
        u = {**ust, "gpu": [k], "porty": (60000 + 10 * n, 60001 + 10 * n)}
        zadania.dodaj(f"Szkielet {'do skutku ' if s.do_skutku else ''}#{n + 1} ({len(g)}) GPU{k}", szkielet.uruchom_z_procesem,
                      g, u, tory=(f"gpu{k}",), wylacznie=len(tory) == 1)
    return {"ok": True, "instancji": sum(1 for g in grupy if g)}


@app.get("/api/szkielet/postacie")
def szkielet_postacie():
    return {"postacie": szkielet.postacie_zatwierdzone() if wspolne.output() else []}


class Idy(BaseModel):
    ids: list[str]
    proc: float = 0.08
    k: float = 2.5


@app.post("/api/szkielet/sklej")
def szkielet_sklej(i: Idy):
    _wymagaj_output()
    for n in range(0, len(i.ids), 10):
        zadania.dodaj(f"Sklejenie ({len(i.ids[n:n + 10])})", szkielet.sklej, i.ids[n:n + 10], tory=("cpu",), wylacznie=False)
    return {"ok": True}


@app.post("/api/szkielet/kontrola")
def szkielet_kontrola(i: Idy):
    _wymagaj_output()
    zadania.dodaj(f"Nazwy + kontrola ({len(i.ids)})", szkielet.kontrola, i.ids, tory=("cpu",), wylacznie=False)
    return {"ok": True}


@app.post("/api/szkielet/wagi")
def szkielet_wagi(i: Idy):
    _wymagaj_output()
    for n in range(0, len(i.ids), 10):
        zadania.dodaj(f"Poprawka wag ({len(i.ids[n:n + 10])})", szkielet.wagi, i.ids[n:n + 10], {"proc": i.proc, "k": i.k}, tory=("cpu",), wylacznie=False)
    return {"ok": True}


@app.post("/api/szkielet/ruch")
def szkielet_ruch(i: Idy):
    _wymagaj_output()
    for n in range(0, len(i.ids), 10):
        zadania.dodaj(f"Test ruchu ({len(i.ids[n:n + 10])})", szkielet.test_ruchu, i.ids[n:n + 10], tory=("cpu",), wylacznie=False)
    return {"ok": True}


@app.post("/api/szkielet/pokaz")
def szkielet_pokaz(s: Sciezka):
    if not wspolne.dozwolony(s.sciezka, WYBRANE) or not Path(s.sciezka).is_file():
        raise HTTPException(404)
    try:
        szkielet.pokaz(s.sciezka)
    except RuntimeError as e:
        raise HTTPException(500, str(e))
    return {"ok": True}


# ---------- karta 5: Animacja ----------
@app.get("/api/animacja/wyniki")
def animacja_wyniki():
    if wspolne.output() is None:
        return {"presety": animacja.presety(), "ruchy": [], "postacie": [], "wyniki": []}
    return {"presety": animacja.presety(), "ruchy": animacja.ruchy(), "postacie": animacja.postacie(),
            "wyniki": animacja.wyniki()}


class Ruchy(BaseModel):
    zadania: list[dict]      # [{nazwa, kroki: [{prompt, sekundy}]}]
    seed: int | None = 42
    warianty: int = 1
    kroki_dyfuzji: int = 100


@app.post("/api/animacja/generuj")
def animacja_generuj(r: Ruchy):
    _wymagaj_output()
    if not r.zadania:
        raise HTTPException(400, "nie wybrano ruchów")
    zadania.dodaj(f"Kimodo – ruchy ({len(r.zadania)})", animacja.generuj, r.zadania, r.model_dump(exclude={"zadania"}), tory=("gpu0",))
    return {"ok": True}


class Naloz(BaseModel):
    postacie: list[dict]     # [{model, id?}]
    ruchy: list[str]
    fbx: bool = True
    w_miejscu: bool = False


@app.post("/api/animacja/naloz")
def animacja_naloz(n: Naloz):
    _wymagaj_output()
    if not n.postacie or not n.ruchy:
        raise HTTPException(400, "wybierz postacie i ruchy")
    zadania.dodaj(f"Nałóż ruchy ({len(n.postacie)} postaci × {len(n.ruchy)})", animacja.naloz, n.postacie, n.ruchy,
                  n.model_dump(exclude={"postacie", "ruchy"}), tory=("cpu",))
    return {"ok": True}


class OcenaKlipu(BaseModel):
    postac: str
    klip: str
    ocena: str | None


@app.post("/api/animacja/ocena_klipu")
def animacja_ocena_klipu(o: OcenaKlipu):
    _wymagaj_output()
    if o.ocena == "odrzucony":                       # klip znika z pliku postaci – przebudowa bez niego
        zadania.dodaj(f"Usuń klip {o.klip} z {o.postac}", animacja.usun_klip, o.postac, o.klip, tory=("cpu",))
        return {"w_kolejce": True}
    return animacja.ocen_klip(o.postac, o.klip, o.ocena)


@app.post("/api/animacja/pokaz_ruch")
def animacja_pokaz_ruch(s: Sciezka):
    if not wspolne.dozwolony(s.sciezka, WYBRANE) or not Path(s.sciezka).is_file():
        raise HTTPException(404)
    try:
        animacja.pokaz_ruch(s.sciezka)
    except RuntimeError as e:
        raise HTTPException(500, str(e))
    return {"ok": True}


@app.post("/api/animacja/pokaz_postac")
def animacja_pokaz_postac(s: Sciezka):
    if not wspolne.dozwolony(s.sciezka, WYBRANE) or not Path(s.sciezka).is_file():
        raise HTTPException(404)
    animacja.pokaz_postac(s.sciezka)
    return {"ok": True}


class PozycjaListy(BaseModel):
    nazwa: str = ""
    kroki: list[dict] = []   # [{prompt, sekundy}] – 1 krok = ruch, 2+ = seria


@app.post("/api/animacja/lista_dodaj")
def animacja_lista_dodaj(p: PozycjaListy):
    try:
        return {"presety": animacja.dodaj_do_listy(p.nazwa, p.kroki)}
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.post("/api/animacja/lista_usun")
def animacja_lista_usun(p: PozycjaListy):
    return {"presety": animacja.usun_z_listy(p.nazwa)}


# ---------- karta 5: Tekstury (TRELLIS.2 po częściach) ----------
@app.get("/api/tekstury/wyniki")
def tekstury_wyniki():
    if wspolne.output() is None:
        return {"wyniki": [], "gotowe": []}
    return {"wyniki": tekstury.wyniki(), "gotowe": tekstury.gotowe(), "tex_czesc": tekstury.TEX_CZESC, "tex_caly": tekstury.TEX_CALY,
            "wyostrz": tekstury.COMFY_PYTHON.is_file()}


class Tekstury(BaseModel):
    elementy: list[dict]     # jak z gotowe(): [{id, model, rig?, model_clean, tryb, obraz_przod, obraz_tyl, kategoria?...}]
    gpu: list[int] = [0, 1, 2]
    tex_czesc: int = 2048
    tex_caly: int = 4096
    wyostrz: bool = True
    formaty: list[str] = ["glb", "fbx"]


@app.post("/api/tekstury/uruchom")
def tekstury_uruchom(t: Tekstury):
    _wymagaj_output()
    if not t.elementy:
        raise HTTPException(400, "nie zaznaczono modeli")
    gpu = [g for g in t.gpu if g in (0, 1, 2)] or [0]
    zadania.dodaj(f"Tekstury ({len(t.elementy)})", tekstury.uruchom, t.elementy, {**t.model_dump(exclude={"elementy"}), "gpu": gpu},
                  tory=wspolne.tory_gpu(gpu))
    return {"ok": True}


# ---------- karta 1: postać z opisu, manifest uzupełnień (proces 3.11.2026) ----------
class Graf(BaseModel):
    manifest: str
    ids: list[str] = []
    seed: int = 42
    dodatek: str = ""


@app.post("/api/grafiki/postacie")
def graf_postacie(g: Graf):
    _wymagaj_output()
    if not Path(g.manifest).is_file():
        raise HTTPException(400, "nie ma takiego manifestu")
    wspolne.zapisz_ustawienia(manifest_postaci=g.manifest)
    return {"postacie": grafiki.postacie_manifestu(g.manifest)}


@app.get("/api/grafiki/manifesty")
def graf_manifesty():
    u = wspolne.ustawienia()
    return {"postaci": u.get("manifest_postaci"), "uzupelnien": u.get("manifest_uzupelnien")}


class Szablon(BaseModel):
    poczatek: str = ""
    koniec: str = ""
    obetnij: str = ""


@app.get("/api/grafiki/szablon")
def graf_szablon():
    return {"szablon": grafiki.szablon() if wspolne.output() else {}, "z_pliku": grafiki.szablon_z_pliku()}


@app.post("/api/grafiki/szablon")
def graf_szablon_zapisz(sz: Szablon):
    _wymagaj_output()
    grafiki.zapisz_szablon(sz.poczatek, sz.koniec, sz.obetnij)
    return {"ok": True}


@app.post("/api/grafiki/postac_z_opisu")
def graf_postac(g: Graf):
    _wymagaj_output()
    zadania.dodaj(f"Postać z opisu ({len(g.ids)})", grafiki.postac_z_opisu, g.manifest, g.ids, g.seed, g.dodatek, tory=("gpu0", "gpu1"))
    return {"ok": True}


@app.post("/api/grafiki/akceptuj")
def graf_akceptuj(g: Graf):
    _wymagaj_output()
    return {"wyniki": [grafiki.akceptuj_postac(i) for i in g.ids]}


@app.post("/api/grafiki/manifest_uzupelnien")
def graf_uzup(g: Graf):
    _wymagaj_output()
    wspolne.zapisz_ustawienia(manifest_uzupelnien=g.manifest)
    zadania.dodaj("Manifest uzupełnień (Qwen)", grafiki.manifest_uzupelnien, g.manifest, tory=("gpu0", "gpu1"))
    return {"ok": True}


# ---------- karta 3: przygotowanie przedmiotów i modułów z manifestu (proces 3.11.2026) ----------
class Przyg(BaseModel):
    manifest: str
    elementy: list[dict] = []


@app.post("/api/przygotowanie/pozycje")
def przyg_pozycje(p: Przyg):
    _wymagaj_output()
    if not Path(p.manifest).is_file():
        raise HTTPException(400, "nie ma takiego manifestu")
    wspolne.zapisz_ustawienia(manifest_przygotowanie=p.manifest)
    return {"pozycje": przygotowanie.czytaj(p.manifest)}


@app.get("/api/przygotowanie/manifest")
def przyg_manifest():
    return {"manifest": wspolne.ustawienia().get("manifest_przygotowanie")}


@app.post("/api/przygotowanie/uruchom")
def przyg_uruchom(p: Przyg):
    _wymagaj_output()
    for n in range(0, len(p.elementy), 10):
        zadania.dodaj(f"Przygotowanie ({len(p.elementy[n:n + 10])})", przygotowanie.uruchom, p.manifest, p.elementy[n:n + 10], tory=("cpu",), wylacznie=False)
    return {"ok": True}


# ---------- tekstury postaci (proces 3.11.2026): profile, korekta koloru, tekstura, twarz, zatwierdzanie ----------
@app.get("/api/postacie/lista")
def postacie_lista():
    return {"postacie": postacie.lista() if wspolne.output() else []}


@app.get("/api/postacie/profile_podglad")
def postacie_profile_podglad(id: str):
    _wymagaj_output()
    return postacie.podglad_profili(id)


class PostProfile(BaseModel):
    ids: list[str]
    widoki: list[str] = ["profil_lewy", "profil_prawy"]
    seed: int = 42
    od_nowa: bool = True          # False = dokończ przerwane (gotowe profile zostają)


@app.post("/api/postacie/profile")
def postacie_profile(p: PostProfile):
    _wymagaj_output()
    if not p.ids:
        raise HTTPException(400, "nie zaznaczono postaci na liście")
    def zadanie(ids, widoki, seed, log, postep, od_nowa=p.od_nowa):
        postacie.profile(ids, widoki, seed, log, postep, od_nowa=od_nowa)
    zadania.dodaj(f"Profile Qwen ({len(p.ids)}){'' if p.od_nowa else ' – dokończ'}", zadanie, p.ids, p.widoki, p.seed, tory=("gpu0", "gpu1", "gpu2"))  # gpu2: upscale weryfikacji (RTX 3060)
    return {"ok": True}


class PostWybor(BaseModel):
    id: str
    lewy: str = "bez_zmian"
    prawy: str = "bez_zmian"
    od: float | None = None
    do: float | None = None
    strony: list[str] = ["lewy", "prawy"]
    lustro: str | None = None
    metoda: str = "materialy"     # korekta koloru: materialy | pasy


@app.post("/api/postacie/przyjmij_profile")
def postacie_przyjmij_profile(w: PostWybor):
    _wymagaj_output()
    return postacie.przyjmij_profile(w.id, w.lewy, w.prawy)


@app.post("/api/postacie/korekta")
def postacie_korekta(w: PostWybor):
    _wymagaj_output()
    try:
        return postacie.korekta(w.id, w.od, w.do, w.metoda)
    except RuntimeError as e:
        raise HTTPException(500, str(e))


@app.post("/api/postacie/przyjmij_korekte")
def postacie_przyjmij_korekte(w: PostWybor):
    _wymagaj_output()
    return postacie.przyjmij_korekte(w.id, w.strony, w.lustro)


class PostIdy(BaseModel):
    ids: list[str]
    kolor: bool = False
    dociagniecie: str = "zawsze"  # zawsze (domyślnie – autor 3.11.2026) | auto (pokrycie < 95 %) | nigdy


@app.post("/api/postacie/tekstura")
def postacie_tekstura(p: PostIdy):
    _wymagaj_output()
    if not p.ids:
        raise HTTPException(400, "nie zaznaczono postaci na liście")
    for i in p.ids:                       # każda postać osobno – kilka naraz (upscale SeedVR2 na 3090 z blokadą flock, reszta CPU)
        zadania.dodaj(f"Tekstura {i}", postacie.tekstura, [i], {"dociagniecie": p.dociagniecie}, tory=("gpu0",), wylacznie=False)
    return {"ok": True}


class PostKolorPasy(BaseModel):
    ids: list[str]
    metoda: str = "materialy"     # materialy (domyślna od 27.11.2026, test 12) | pasy
    od: float | None = None       # pasy OD–DO (ułamek wysokości od góry) dopasowane do tyłu, np. spódnica 0.36–0.93
    do: float | None = None


@app.post("/api/postacie/kolor")
def postacie_kolor(p: PostKolorPasy):
    _wymagaj_output()
    if not p.ids:
        raise HTTPException(400, "nie zaznaczono postaci na liście")
    if p.metoda not in postacie.METODY_KOLORU:
        raise HTTPException(400, f"nieznana metoda: {p.metoda}")
    def zadanie(ids, log, postep, od=p.od, do=p.do, metoda=p.metoda):
        postacie.kolor(ids, log, postep, od, do, metoda)
    zadania.dodaj(f"Dopasuj kolory {'po materiałach' if p.metoda == 'materialy' else 'pasami'} ({len(p.ids)})", zadanie, p.ids,
                  tory=("gpu2",) if p.metoda == "materialy" else ("cpu",), wylacznie=p.metoda == "materialy")
    return {"ok": True}


class PostKolor(BaseModel):
    id: str
    tak: bool


@app.post("/api/postacie/przyjmij_kolor")
def postacie_przyjmij_kolor(k: PostKolor):
    _wymagaj_output()
    try:
        return postacie.przyjmij_kolor(k.id, k.tak)
    except RuntimeError as e:
        raise HTTPException(400, str(e))


@app.post("/api/postacie/twarz")
def postacie_twarz(p: PostIdy):
    _wymagaj_output()
    if not p.ids:
        raise HTTPException(400, "nie zaznaczono postaci na liście")
    zadania.dodaj(f"Twarz po nosie ({len(p.ids)})", postacie.twarz_nos, p.ids, tory=("cpu",), wylacznie=False)
    return {"ok": True}


@app.post("/api/postacie/zatwierdz")
def postacie_zatwierdz(p: PostIdy):
    _wymagaj_output()
    if not p.ids:
        raise HTTPException(400, "nie zaznaczono postaci na liście")
    return {"przeniesione": postacie.zatwierdz(p.ids)}


class PaczkaRuch(BaseModel):
    od: int = 0
    ile: int = 10
    filtr: str = ""          # np. "_wagi" = tylko wersje po poprawce wag


@app.post("/api/animacja/paczka")
def animacja_paczka(p: PaczkaRuch):
    """Postacie z ruchem (06_animacja/<postać>/podglad_ruchow.blend) w oknie Blendera, po <ile> w rzędzie od pozycji <od>."""
    _wymagaj_output()
    b = sorted(x for x in (wspolne.output() / "06_animacja").glob("*/podglad_ruchow.blend") if p.filtr in x.parent.name)
    cz = b[p.od:p.od + p.ile]
    if not cz:
        raise HTTPException(400, "brak postaci z ruchem w tym zakresie")
    wspolne.podglad_paczka([{"plik": str(x), "etykieta": x.parent.name.upper().replace("_WAGI", " (po wagach)").replace("_", "-")} for x in cz])
    return {"ok": True, "pokazane": [x.parent.name for x in cz], "wszystkich": len(b)}


# ---------- wspólne: podgląd paczki w Blenderze (każda karta) ----------
class Paczka(BaseModel):
    elementy: list[dict]          # [{plik (glb|blend), etykieta, wzrost_m?, size_cm?}]
    odstep_m: float = 1.9
    ukryj_szkielet: bool = True


@app.post("/api/podglad/paczka")
def podglad_paczka(p: Paczka):
    if not p.elementy:
        raise HTTPException(400, "nic do pokazania")
    wspolne.podglad_paczka(p.elementy, p.odstep_m, p.ukryj_szkielet)
    return {"ok": True, "ile": len(p.elementy)}


# ---------- karta 7: Eksport do silnika (Unreal) ----------
@app.get("/api/eksport/wyniki")
def eksport_wyniki():
    manifest = wspolne.ustawienia().get("manifest_eksport")
    if wspolne.output() is None:
        return {"gotowe": [], "indeks": [], "licznik": {"manifest": manifest}, "konfig": eksport.konfig()}
    return {"gotowe": eksport.gotowe(), "indeks": eksport.indeks(), "licznik": eksport.licznik(manifest),
            "konfig": eksport.konfig()}


class Eksport(BaseModel):
    elementy: list[dict]     # [{model, id_eksportu, szkielet, kategoria?, manifest?, origin?, zrodlo_obraz?}] – jak z gotowe()


@app.post("/api/eksport/uruchom")
def eksport_uruchom(e: Eksport):
    _wymagaj_output()
    if not e.elementy:
        raise HTTPException(400, "nie zaznaczono modeli")
    zadania.dodaj(f"Eksport do Unreala ({len(e.elementy)})", eksport.uruchom, e.elementy, {}, tory=("cpu",))
    return {"ok": True}


class TestFbx(BaseModel):
    ids: list[str]


@app.post("/api/eksport/test_fbx")
def eksport_test_fbx(t: TestFbx):
    """Test eksportu pod Unreal bez Unreala – Blender w tle (autor 27.11.2026)."""
    _wymagaj_output()
    if not t.ids:
        raise HTTPException(400, "zaznacz modele w indeksie")
    zadania.dodaj(f"Test FBX ({len(t.ids)})", eksport.test_fbx, t.ids, tory=("cpu",), wylacznie=False)
    return {"ok": True}


# ---------- ⚙ Ścieżki (autor 27.11.2026: każdą ścieżkę da się zmienić w UI) ----------
@app.get("/api/sciezki")
def sciezki_lista():
    return {"sciezki": wspolne.sciezki.wszystkie(), "plik": str(wspolne.sciezki.PLIK)}


class SciezkiZmiany(BaseModel):
    zmiany: dict[str, str | None]      # klucz -> wartość (None albo pusta domyślna = przywróć domyślną)


@app.post("/api/sciezki")
def sciezki_zapisz(z: SciezkiZmiany):
    try:
        wspolne.sciezki.zapisz(z.zmiany)
    except KeyError as e:
        raise HTTPException(400, str(e))
    return {"sciezki": wspolne.sciezki.wszystkie()}


class SciezkaWybor(BaseModel):
    klucz: str


@app.post("/api/sciezki/wybierz")
def sciezki_wybierz(w: SciezkaWybor):
    o = wspolne.sciezki.OPISY.get(w.klucz)
    if o is None:
        raise HTTPException(400, "nieznany klucz")
    if o[1] == "folder":
        f = wspolne.wybierz_folder(f"Wybierz folder: {o[3]}")
    else:
        r = wspolne._zenity([f"--title=Wybierz plik: {o[3]}"]); f = r[0] if r else None
    return {"sciezka": f}


# ---------- karta 8: Tło 2D (autor 27.11.2026) ----------
FOLDERY_TLA: set[str] = set()        # foldery wybrane pickerem w karcie – tylko z nich wolno serwować podglądy


def _tlo_folder(folder: str) -> str:
    f = str(Path(folder).resolve())
    if f not in FOLDERY_TLA:
        raise HTTPException(403, "folder nie był wybrany w tej sesji – wybierz go ponownie")
    return f


def _tlo_podglady(w: dict) -> dict:
    WYBRANE.update(str(Path(x[k]).resolve()) for x in w.get("pozycje", []) for k in ("zrodlo", "wynik") if x.get(k))
    return w


@app.post("/api/tlo/wybierz")
def tlo_wybierz():
    f = wspolne.wybierz_folder("Wybierz folder z grafikami (tło do usunięcia)")
    if not f:
        return {"anulowano": True}
    FOLDERY_TLA.add(str(Path(f).resolve()))
    return _tlo_podglady(tlo2d.wyniki(f))


@app.get("/api/tlo/wyniki")
def tlo_wyniki(folder: str):
    return _tlo_podglady(tlo2d.wyniki(_tlo_folder(folder)))


class TloFolder(BaseModel):
    folder: str


@app.post("/api/tlo/pokaz")
def tlo_pokaz(t: TloFolder):
    W = Path(_tlo_folder(t.folder)) / "bez tla"
    if not W.is_dir():
        raise HTTPException(404, "folder „bez tla” jeszcze nie istnieje")
    clean.otworz_folder(str(W))
    return {"ok": True}


class Tlo(BaseModel):
    folder: str
    nadpisz: bool = False


@app.post("/api/tlo/uruchom")
def tlo_uruchom(t: Tlo):
    f = _tlo_folder(t.folder)
    zadania.dodaj(f"Usuń tło 2D ({Path(f).name})", tlo2d.uruchom, f, t.nadpisz, tory=("gpu2",))
    return {"ok": True}


class Wzrost(BaseModel):
    id: str
    wzrost: float | None = None    # None = usuń ręczny wpis (wraca reguła tabela > manifest > 1,70 m)


@app.post("/api/eksport/wzrost")
def eksport_wzrost(w: Wzrost):
    """Ręczny wzrost postaci z karty eksportu -> configs/wzrost_postaci.json (autor 27.11.2026)."""
    try:
        return eksport.zapisz_wzrost(w.id, w.wzrost)
    except ValueError as e:
        raise HTTPException(400, str(e))


class Lista(BaseModel):
    ids: list[str] = []
    dopusc_uwagi: bool = True


@app.post("/api/unreal/test")
def unreal_test(l: Lista):
    _wymagaj_output()
    if not l.ids:
        raise HTTPException(400, "nie zaznaczono assetów")
    zadania.dodaj(f"Test w Unrealu ({len(l.ids)})", unreal.test, l.ids, tory=("cpu",))
    return {"ok": True}


@app.post("/api/unreal/do_gry")
def unreal_do_gry(l: Lista):
    _wymagaj_output()
    if not l.ids:
        raise HTTPException(400, "nie zaznaczono assetów")
    zadania.dodaj(f"Do folderu gry ({len(l.ids)})", unreal.do_gry, l.ids, tory=("cpu",), wylacznie=False)
    return {"ok": True}


@app.post("/api/unreal/import")
def unreal_import():
    zadania.dodaj("Import do projektu gry", unreal.import_gry, tory=("cpu",))
    return {"ok": True}


@app.post("/api/eksport/manifest")
def eksport_manifest(m: Manifest):
    """Manifest do licznika braków (ścieżka zapamiętana w ustawieniach); pusta ścieżka = bez manifestu."""
    sciezka = m.sciezka.strip() or None
    if sciezka and not Path(sciezka).is_file():
        raise HTTPException(400, "nie ma takiego pliku")
    wspolne.zapisz_ustawienia(manifest_eksport=sciezka)
    return {"licznik": eksport.licznik(sciezka) if wspolne.output() else {"manifest": sciezka}}


app.mount("/static", StaticFiles(directory=UI / "static"), name="static")
atexit.register(qwen.USLUGA.zatrzymaj)
wspolne.sprzataj_tmp("zadanie", "qwen", "podglad")   # resztki plików tymczasowych z poprzedniej sesji

if __name__ == "__main__":
    print("UI pipeline'u 3D: http://127.0.0.1:8111  (Ctrl+C kończy pracę i zatrzymuje uruchomione przez UI usługi)")
    uvicorn.run(app, host="127.0.0.1", port=8111, log_level="warning")
