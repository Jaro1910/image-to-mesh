"""Kolejka zadań z torami: zadanie zajmuje tory (np. {"gpu0"}, {"gpu0", "gpu1"} dla Qwena, {"cpu"} dla Blendera).
Domyślnie zadanie zajmuje tor w całości (wylacznie=True): zadania o wspólnym torze czekają. Zadanie z wylacznie=False zajmuje
jedno miejsce na torze – na jednej karcie idzie wtedy kilka instancji naraz (POJEMNOSC; zasada autora 3.11.2026: wszystkie karty,
po kilka instancji). Log trafia do terminala serwera i do UI."""
import threading
import time
import traceback

TORY = ("gpu0", "gpu1", "gpu2", "cpu")
POJEMNOSC = {"gpu0": 3, "gpu1": 3, "gpu2": 2, "cpu": 8}      # instancje na tor dla zadań wylacznie=False
_kolejka: list = []                                   # [(nazwa, funkcja, args, tory, wylacznie)]
_log: list[str] = []
_aktywne: dict = {}                                   # nazwa -> {"postep": {...}, "tory": [...], "od": czas}
_zajete: dict = {}                                    # tor -> zajęte miejsca
_blokada = threading.Lock()
_sygnal = threading.Condition(_blokada)


def log(tekst: str) -> None:
    linia = f"{time.strftime('%H:%M:%S')}  {tekst}"
    print(linia, flush=True)
    with _blokada:
        _log.append(linia)
        del _log[:-500]


def dodaj(nazwa: str, funkcja, *args, tory=("gpu0",), wylacznie=True) -> None:
    """tory: które zasoby zadanie zajmuje; ("gpu0",) domyślnie (RTX 3090), ("cpu",) dla Blendera i eksportu.
    wylacznie=False: jedna instancja z kilku na torze (POJEMNOSC)."""
    tory = tuple(sorted(set(tory) & set(TORY))) or ("cpu",)
    with _blokada:
        _kolejka.append((nazwa, funkcja, args, tory, wylacznie))
        _sygnal.notify_all()
    log(f"w kolejce: {nazwa} [{', '.join(tory)}{'' if wylacznie else ', instancja'}]")


def _potrzeba(tory, wylacznie) -> dict:
    return {t: (POJEMNOSC[t] if wylacznie else 1) for t in tory}


def _wolne(tory, wylacznie) -> bool:
    return all(_zajete.get(t, 0) + n <= POJEMNOSC[t] for t, n in _potrzeba(tory, wylacznie).items())


def stan(od: int = 0) -> dict:
    with _blokada:
        aktywne = {n: {"postep": a["postep"], "tory": a["tory"], "sekund": int(time.monotonic() - a["od"])} for n, a in _aktywne.items()}
        pierwsze = next(iter(_aktywne), None)
        return {"aktywne": pierwsze, "aktywne_lista": aktywne, "postep": _aktywne[pierwsze]["postep"] if pierwsze else None,
                "czeka": len(_kolejka), "zajete_tory": sorted(t for t, n in _zajete.items() if n),
                "zajete_miejsca": {t: f"{_zajete.get(t, 0)}/{POJEMNOSC[t]}" for t in TORY}, "log": _log[od:], "log_dlugosc": len(_log)}


def _wykonaj(nazwa, funkcja, args, tory, wylacznie=True):
    def postep(i, n, ident, krok, kroki):
        with _blokada:
            if nazwa in _aktywne:
                _aktywne[nazwa]["postep"] = {"element": i, "z": n, "id": ident, "krok": krok, "kroki": kroki}
    log(f"START: {nazwa} [{', '.join(tory)}]")
    try:
        funkcja(*args, log, postep)
        log(f"KONIEC: {nazwa}")
    except RuntimeError as e:         # spodziewane (zajęta karta, brak wyniku) – sam komunikat
        log(f"BŁĄD: {nazwa}: {e}")
    except Exception as e:            # noqa: BLE001 – błąd programu: komunikat + traceback w terminalu
        log(f"BŁĄD: {nazwa}: {e}")
        traceback.print_exc()
    with _blokada:
        ostatnie = len(_aktywne) <= 1
    if ostatnie:                          # wspólny katalog tymczasowy – czyszczony dopiero, gdy nic innego nie działa (instancje!)
        try:
            from . import wspolne
            wspolne.sprzataj_tmp()            # pliki tymczasowe narzędzi nie zostają na dysku
        except Exception:                 # noqa: BLE001
            pass
    with _blokada:
        _aktywne.pop(nazwa, None)
        for t, n in _potrzeba(tory, wylacznie).items():
            _zajete[t] = max(0, _zajete.get(t, 0) - n)
        _sygnal.notify_all()


def _petla():
    while True:
        with _blokada:
            while True:
                gotowe = next((z for z in _kolejka if _wolne(z[3], z[4])), None)
                if gotowe is not None:
                    break
                _sygnal.wait()
            _kolejka.remove(gotowe)
            nazwa, funkcja, args, tory, wylacznie = gotowe
            n = nazwa
            k = 2
            while n in _aktywne:                      # dwa zadania o tej samej nazwie naraz – rozróżniamy numerem
                n = f"{nazwa} #{k}"
                k += 1
            _aktywne[n] = {"postep": None, "tory": list(tory), "od": time.monotonic()}
            for t, k_ in _potrzeba(tory, wylacznie).items():
                _zajete[t] = _zajete.get(t, 0) + k_
        threading.Thread(target=_wykonaj, args=(n, funkcja, args, tory, wylacznie), daemon=True).start()


threading.Thread(target=_petla, daemon=True).start()
