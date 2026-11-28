"""Karta 1 – grafiki (proces 3.11.2026).

Postać z opisu: prompt = początek z UI + dodatkowe zdania + opis z manifestu (ucięty od frazy z UI, jeśli podana) + koniec z UI.
Styl i układ arkusza NIE są wpisane na sztywno – podaje je autor w UI (zapamiętane osobno dla każdego folderu output);
szablon z pliku „szablon_postaci” (⚙ Ścieżki; przykład: pipeline_postacie/prompty_opisane.json) można tylko wczytać przyciskiem. Bez filtra qwen.prompt_arkusza.
1792×1024, 20 kroków, cfg 4,0. Wynik: 01_qwen/generate/<slug>.png + 01_qwen/widoki/<slug>_przod|_tyl.png; akceptacja kopiuje
przód i tył do postacie_zatwierdzone/<ID>_przod.png, _tyl.png (poprzednie -> postacie_zatwierdzone/stare/<czas>/).
Manifest uzupełnień: pipeline_postacie/generuj_manifest.py (pole widok: pojedynczy / dwa – arkusz cięty na pół; obraz_referencji)."""
import json
import shutil
import subprocess
import time
from pathlib import Path

from . import qwen, wspolne



def szablon_z_pliku() -> dict:
    """Do wczytania przyciskiem w UI (nie używany automatycznie)."""
    p = next(iter(json.loads(wspolne.sc("szablon_postaci").read_text()).values()))
    return {"poczatek": p[:p.index("Accurately depict")], "koniec": p[p.index("In a richly"):], "obetnij": "Full-body view"}


def szablon() -> dict:
    """Szablon dla bieżącego folderu output (ustawienia programu, klucz = folder)."""
    return (wspolne.ustawienia().get("szablony_postaci") or {}).get(str(wspolne.output()), {"poczatek": "", "koniec": "", "obetnij": ""})


def zapisz_szablon(poczatek: str, koniec: str, obetnij: str) -> None:
    w = dict(wspolne.ustawienia().get("szablony_postaci") or {}); w[str(wspolne.output())] = {"poczatek": poczatek, "koniec": koniec, "obetnij": obetnij}
    wspolne.zapisz_ustawienia(szablony_postaci=w)


def opis(prompt: str, obetnij: str = "") -> str:
    return prompt[:prompt.index(obetnij)].strip() if obetnij and obetnij in prompt else prompt.strip()


def postacie_manifestu(manifest: str) -> list[dict]:
    d = json.loads(Path(manifest).read_text()); A = d["assets"] if isinstance(d, dict) else d; z = wspolne.output() / "postacie_zatwierdzone"
    ob = szablon().get("obetnij", "")
    return [{"id": a["id"], "opis": opis(a.get("prompt", ""), ob), "zatwierdzona": (z / f"{a['id']}_przod.png").exists(),
             "wygenerowana": (wspolne.output() / "01_qwen/generate" / f"{wspolne.slug(a['id'])}_opis.png").exists()}
            for a in A if a.get("category") in ("character", "creature")]


def postac_z_opisu(manifest: str, ids: list[str], seed: int, dodatek: str, log, postep) -> None:
    """dodatek: dodatkowe zdania przed opisem (np. wzmocniony blok dłoni) – wyłącznie pozytywne sformułowania."""
    sz = szablon(); glowa, ogon = sz.get("poczatek", ""), sz.get("koniec", "")
    M = {p["id"]: p for p in postacie_manifestu(manifest)}; G = wspolne.output() / "01_qwen/generate"; G.mkdir(parents=True, exist_ok=True)
    log(f"szablon: początek {len(glowa)} znaków, koniec {len(ogon)} znaków, ucięcie opisu od: {sz.get('obetnij') or '—'}")
    qwen.USLUGA.uruchom(log)
    try:
        for n, i in enumerate(ids, 1):
            s = wspolne.slug(i) + "_opis"; prompt = " ".join(x.strip() for x in (glowa, dodatek, M[i]["opis"], ogon) if x and x.strip())
            postep(n, len(ids), i, 0, 1)
            qwen._wywolaj(prompt, 1792, 1024, 20, 4.0, seed, [], G, s, {"rodzaj": "generate", "manifest_id": i, "dwa_widoki": True, "prompt_pelny": prompt}, lambda k, m: None)
            qwen.rozetnij_arkusz(G / f"{s}.png", s); log(f"[{n}/{len(ids)}] {i}: arkusz gotowy (seed {seed})")
    finally:
        qwen.USLUGA.zatrzymaj(log)


def akceptuj_postac(i: str) -> dict:
    o = wspolne.output(); s = wspolne.slug(i) + "_opis"; W = o / "01_qwen/widoki"; Z = o / "postacie_zatwierdzone"; Z.mkdir(exist_ok=True)
    st = Z / "stare" / time.strftime("%m%d_%H%M%S")
    for v in ("przod", "tyl"):
        if (Z / f"{i}_{v}.png").exists():
            st.mkdir(parents=True, exist_ok=True); shutil.move(str(Z / f"{i}_{v}.png"), st / f"{i}_{v}.png")
        shutil.copy2(W / f"{s}_{v}.png", Z / f"{i}_{v}.png")
    return {"ok": True}


def manifest_uzupelnien(manifest: str, log, postep) -> None:
    wspolne.na_zywo([wspolne.sc("python_trellis"), wspolne.CODE / "pipeline_postacie/generuj_manifest.py", manifest], log, wspolne.log_plik("manifest_uzupelnien"),
                    cwd=str(wspolne.CODE), env=wspolne.env_narzedzi(PYTORCH_CUDA_ALLOC_CONF="expandable_segments:True"))
