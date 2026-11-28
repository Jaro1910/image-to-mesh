"""Karta 7 – Unreal: test importu (projekt testowy), kopia do folderu gry, import do projektu gry (3.11.2026).

Test: każdy FBX z 07_eksport importowany do projektu testowego (/Game/Test/<ID>) z materiałem MI_<ID> (scripts/proces/ue_import.py),
potem ocena: błędy (blokują kopię) i uwagi (decyzja autora). Wynik: 07_eksport/<ID>/test_ue.json + pole „test_ue” w indeksie.
Kopia: nie importowane assety 3d/<kategoria>/<ID>/ (FBX, T_BC, T_ORM, raport) + nie importowane textury 2d/<kategoria>/<ID>/ (obraz źródłowy;
postacie: przód i tył). Import: wszystko z „nie importowane assety 3d” do projektu gry (/Game/Assety/<kategoria>/<ID>), wznawialny."""
import json
import shutil
import subprocess
import time
from pathlib import Path

import numpy as np
from PIL import Image

from . import eksport, wspolne

SKRYPT = wspolne.CODE / "scripts/proces/ue_import.py"
DOM_ORM = wspolne.CODE / "configs/ue/T_Domyslna_ORM.png"


def ust() -> dict:
    """configs/eksport.json „unreal” + ścieżki z ustawień (⚙ Ścieżki: unreal_editor, unreal_projekt_test, unreal_projekt_gry, folder_gry)."""
    u = dict(eksport.konfig().get("unreal", {}))
    for k, kl in (("editor_cmd", "unreal_editor"), ("projekt_test", "unreal_projekt_test"), ("projekt_gry", "unreal_projekt_gry"), ("folder_gry", "folder_gry")):
        u[k] = str(wspolne.sc(kl))
    return u


def _commandlet(projekt: str, fbx: list[str], baza: Path, cel: str, wynik: Path, log, postep, wznow=False) -> None:
    """Partie po 40 – każda w osobnym uruchomieniu edytora (pamięć)."""
    u = ust(); LOG = wspolne.log_plik("unreal")
    for n in range(0, len(fbx), 40):
        cz = fbx[n:n + 40]; plik = wynik.with_suffix(f".partia{n // 40}.txt"); plik.write_text("\n".join(cz))
        postep(min(n + 40, len(fbx)), len(fbx), f"Unreal: partia {n // 40 + 1}", 0, 1)
        env = wspolne.env_narzedzi(PARTIA=str(plik), WYNIK=str(wynik), BAZA=str(baza), CEL=cel, DOMYSLNA_ORM=str(DOM_ORM),
                                   BEZ_MATERIALOW=" ".join(u.get("bez_materialow", [])), MASTER=wspolne.ustawienia().get("ue_material_nadrzedny") or "/Game/Materialy/M_Pipeline", WZNOW="1" if wznow else "")
        with open(LOG, "ab") as pl:
            subprocess.run([u["editor_cmd"], projekt, "-run=pythonscript", f"-script={SKRYPT}", "-nullrhi", "-unattended", "-nosplash", "-nopause",
                            f"-log=karta7_{int(time.time())}.log"], stdout=pl, stderr=pl, env=env, cwd=str(Path(u["editor_cmd"]).parent), timeout=3600)
        plik.unlink(missing_ok=True)
        log(f"Unreal: partia {n // 40 + 1}/{(len(fbx) + 39) // 40} zakończona")


def _ocen(w: dict, r: dict, ident: str, kat: str) -> tuple[list, list]:
    """(błędy, uwagi) dla jednego assetu: wynik importu w + raport eksportu r."""
    b, u = [], []
    if not w:
        return ["brak wyniku importu"], u
    if w.get("BLAD"):
        b.append(f"import: {w['BLAD'][:150]}")
    if not w.get("ok"):
        b.append("materiał/tekstura nie podpięte")
    ex = [v * 100 for v in r.get("wymiary_m", [0, 0, 0])]
    if w.get("klasa") == "SkeletalMesh":
        if w.get("kosc0") != "Root": b.append(f"pierwsza kość {w.get('kosc0')} zamiast Root")
        if w.get("bone_N"): b.append(f"nazwy bone_N: {len(w['bone_N'])}")
        if "Head" not in w.get("kz", {}): b.append("brak kości Head")
        h = 2 * w["pol"][2]; dol = w["srodek"][2] - w["pol"][2]
        wz = wspolne.czytaj_json(wspolne.sc("tabela_wzrostu")).get(ident)
        cel_h = 100 * wz if isinstance(wz, (int, float)) else ex[2]
        if abs(h - cel_h) > max(1.0, 0.02 * cel_h): b.append(f"wysokość {h:.1f} cm zamiast {cel_h:.1f}")
        if abs(dol) > 0.5: b.append(f"dół z = {dol:.2f} cm")
        kz = w.get("kz", {})
        if "LeftToeBase" in kz and "Hips" in kz and kz["LeftToeBase"][1] <= kz["Hips"][1]:
            u.append("palce stóp nie przed biodrami (przód +Y?) – obejrzeć szkielet")
    elif w.get("klasa") == "StaticMesh":
        ue = [w["max"][i] - w["min"][i] for i in range(3)]
        if any(abs(ue[i] - ex[i]) > max(1.0, 0.02 * ex[i]) for i in range(3)): b.append(f"wymiary UE {[round(v) for v in ue]} != eksport {[round(v) for v in ex]}")
        if abs(w["min"][2]) > 0.5: b.append(f"dół z = {w['min'][2]:.2f} cm")
    else:
        b.append(f"klasa {w.get('klasa')}")
    return b, u


def _tekstury(kat_e: Path, ident: str, bez_mat: bool) -> list:
    if bez_mat:
        return []
    b = []; pol = ust().get("matowienie_polysk", 0.10)
    try:
        bc = np.asarray(Image.open(kat_e / f"T_{ident}_BC.png").convert("RGB"))
        if bc.std() < 2: b.append("tekstura BC pusta")
        orm = np.asarray(Image.open(kat_e / f"T_{ident}_ORM.png").convert("RGB"))
        if orm[..., 1].min() < round(255 * (1 - pol)) - 1: b.append(f"szorstkość min {orm[..., 1].min() / 255:.2f} < {1 - pol:.2f}")
        if orm[..., 2].max() > round(255 * pol) + 1: b.append(f"metaliczność max {orm[..., 2].max() / 255:.2f}")
    except OSError as e:
        b.append(f"tekstura: {e}")
    return b


def kategoria_gry(wpis: dict) -> str:
    u = ust(); g = (wpis.get("manifest") or {}).get("group") or wpis.get("grupa")
    if g and g in u.get("grupy_na_foldery", {}):
        return u["grupy_na_foldery"][g]
    if wpis.get("szkielet") == "czlowiek":
        return "postacie"
    return u.get("kategorie_na_foldery", {}).get(wpis.get("category") or "", wspolne.slug(wpis.get("category") or "inne"))


def test(ids: list[str], log, postep) -> None:
    kat = eksport._katalog(); wpisy = {w["id"]: w for w in eksport.indeks()}; wybor = [wpisy[i] for i in ids if i in wpisy]
    fbx = [str(kat / w["plik_fbx"]) for w in wybor]
    if not fbx:
        raise RuntimeError("nic do testu – najpierw eksport")
    wynik = kat / f".test_ue_{int(time.time())}.jsonl"
    log(f"Test w Unrealu (projekt testowy): {len(fbx)} assetów")
    _commandlet(ust()["projekt_test"], fbx, kat, "/Game/Test", wynik, log, postep)
    W = {}
    if wynik.exists():
        for l in wynik.read_text().splitlines():
            d = json.loads(l); W[d["id"]] = d
    wynik.unlink(missing_ok=True)
    bez = set(ust().get("bez_materialow", []))
    for w in wybor:
        r = wspolne.czytaj_json(kat / w["id"] / "raport.json"); k = kategoria_gry(w)
        b, u = _ocen(W.get(w["id"]), r, w["id"], k); b += _tekstury(kat / w["id"], w["id"], k in bez)
        t = {"ok": not b, "bledy": b, "uwagi": u, "kategoria_gry": k, "data": time.strftime("%Y-%m-%d %H:%M:%S"), "unreal": W.get(w["id"])}
        wspolne.zapisz_json(kat / w["id"] / "test_ue.json", t)
        wpisy[w["id"]]["test_ue"] = {x: t[x] for x in ("ok", "bledy", "uwagi", "kategoria_gry", "data")}
        log(f"{w['id']}: {'OK' if not b else 'BŁĄD'}" + (f" – {'; '.join(b)}" if b else "") + (f" | UWAGI: {'; '.join(u)}" if u else ""))
    eksport._zapisz_indeks(sorted(wpisy.values(), key=lambda x: x["id"]))


def _obrazy(w: dict) -> list[Path]:
    o = wspolne.output(); i = w["id"]; z = o / "postacie_zatwierdzone"
    if (z / f"{i}_przod.png").exists():
        return [p for p in (z / f"{i}_przod.png", z / f"{i}_tyl.png") if p.exists()]
    return [Path(w["zrodlo_obraz"])] if w.get("zrodlo_obraz") and Path(w["zrodlo_obraz"]).exists() else []


def do_gry(ids: list[str], log, postep, dopusc_uwagi=True) -> None:
    """Kopia do folderu gry tylko assetów z testem OK (uwagi dopuszczone, gdy autor zaakceptował)."""
    kat = eksport._katalog(); G = Path(ust()["folder_gry"]); wpisy = {w["id"]: w for w in eksport.indeks()}
    for n, i in enumerate(ids, 1):
        w = wpisy.get(i); t = (w or {}).get("test_ue") or {}
        if not w or not t.get("ok") or (t.get("uwagi") and not dopusc_uwagi):
            log(f"{i}: pominięty – test w Unrealu {'nie wykonany' if not t else 'z błędami'}"); continue
        k = t["kategoria_gry"]; cel = G / "nie importowane assety 3d" / k / i; obr = G / "nie importowane textury 2d" / k / i
        cel.mkdir(parents=True, exist_ok=True); obr.mkdir(parents=True, exist_ok=True)
        for p in (kat / i).iterdir():
            if p.suffix in (".fbx", ".png") or p.name == "raport.json":
                shutil.copy2(p, cel / p.name)
        for p in _obrazy(w):
            shutil.copy2(p, obr / (p.name if "_przod" in p.name or "_tyl" in p.name else f"{i}{p.suffix}"))
        w["w_grze"] = {"folder": str(cel), "data": time.strftime("%Y-%m-%d %H:%M:%S")}
        postep(n, len(ids), i, 1, 1); log(f"{i} → {cel}")
    eksport._zapisz_indeks(sorted(wpisy.values(), key=lambda x: x["id"]))


def import_gry(log, postep) -> None:
    """Wszystko z „nie importowane assety 3d” do projektu gry; wznawialne (już zaimportowane z wynikiem ok pomijane)."""
    G = Path(ust()["folder_gry"]) / "nie importowane assety 3d"; fbx = sorted(str(p) for p in G.rglob("*.fbx") if ".fbm" not in str(p))
    wynik = Path(ust()["projekt_gry"]).parent / "_import" / "wynik_nie_importowane.jsonl"; wynik.parent.mkdir(exist_ok=True)
    log(f"Import do projektu gry: {len(fbx)} FBX")
    _commandlet(ust()["projekt_gry"], fbx, G, "/Game/Assety", wynik, log, postep, wznow=True)
    W = {}
    for l in wynik.read_text().splitlines():
        d = json.loads(l); W[d["fbx"]] = d
    zle = [d["id"] for d in W.values() if not d["ok"]]
    log(f"Import: OK {sum(d['ok'] for d in W.values())} / {len(fbx)}" + (f", błędy: {', '.join(zle)}" if zle else ""))
