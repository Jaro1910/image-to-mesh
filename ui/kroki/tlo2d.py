"""Karta „Tło 2D” (autor 27.11.2026): folder z grafikami (picker) -> scripts/proces/usun_tlo.py (BiRefNet, RTX 3060) -> kopie bez tła
w podfolderze „bez tla” tego folderu. Oryginały bez zmian."""
from pathlib import Path

from . import wspolne

SKRYPT = wspolne.CODE / "scripts/proces/usun_tlo.py"
ROZ = (".png", ".jpg", ".jpeg", ".webp")


def wyniki(folder: str) -> dict:
    F = Path(folder); W = F / "bez tla"
    if not F.is_dir():
        return {"folder": folder, "blad": "folder nie istnieje", "pozycje": []}
    poz = [{"nazwa": p.name, "zrodlo": str(p), "wynik": str(W / f"{p.stem}.png") if (W / f"{p.stem}.png").exists() else None}
           for p in sorted(F.iterdir()) if p.is_file() and p.suffix.lower() in ROZ]
    return {"folder": str(F), "wyjscie": str(W), "pozycje": poz, "gotowe": sum(1 for x in poz if x["wynik"])}


def uruchom(folder: str, nadpisz: bool, log, postep) -> None:
    w = wyniki(folder); ile = len(w["pozycje"]) if nadpisz else len(w["pozycje"]) - w["gotowe"]; nr = [0]
    postep(0, max(ile, 1), "wycinanie tła: wczytywanie modelu", 0, 1)

    def linia(l):
        if "] " in l and " -> bez tla/" in l:
            nr[0] += 1; postep(nr[0], max(ile, 1), l.split("] ", 1)[-1][:60], nr[0], max(ile, 1))
    kod, wyj = wspolne.na_zywo([wspolne.sc("python_trellis"), "-u", SKRYPT, folder, *(["--nadpisz"] if nadpisz else [])], log, wspolne.log_plik("tlo2d"),
                               na_linie=linia, env=wspolne.env_narzedzi(CUDA_VISIBLE_DEVICES="2"))
    log(f"tło 2D: {'gotowe' if 'KONIEC_TLA' in wyj else 'BŁĄD (log: ' + str(wspolne.log_plik('tlo2d')) + ')'} – {Path(folder) / 'bez tla'}")
