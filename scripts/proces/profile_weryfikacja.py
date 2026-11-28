"""Weryfikacja profili po Qwenie – kroki 3–5 z scripts/tekstury_4w/profile_partia.py (metoda z 1.11.2026, podpięta 27.11.2026
pod kartę postaci na polecenie autora). Prompt i render profilu zostają z pipeline_postacie/kolejka.py (profile_kolejka.py).

Na profil (<output>/05_tekstury/4widoki/<id>/):
  3. upscale x4 (RealESRGAN, RTX 3060) -> wypełnienie tła -> dopasowanie do wzorca bryły (rejestruj_widok.py --wiersze)
     = pokrycie sylwetki (IoU). Wejście: qwen_boki/<widok>_qwen_ok.png (po kontroli kierunku), bez niego <widok>_qwen.png.
  4. pokrycie < 98 % -> druga próba Qwena seedem 7 (ten sam prompt i obrazy co kolejka.py, kontrola kierunku jak w
     profile_kolejka.py) -> ta sama weryfikacja; zostaje lepsza próba.
  5. qwen_boki/weryfikacja_iou.json + <output>/05_tekstury/weryfikacja_iou.json, arkusz <output>/05_tekstury/arkusz_weryfikacji_NN.jpg

Gdy wygrywa seed 7: dotychczasowy <widok>_qwen_ok.png -> <widok>_qwen_ok_s42.png, wynik seeda 7 -> <widok>_qwen_ok.png
(z niego karta postaci bierze profil). Surowe wyniki Qwena (<widok>_qwen.png, <widok>_qwen_s7.png) nie są zmieniane.

    envs/trellis2/bin/python scripts/proces/profile_weryfikacja.py [--widoki profil_lewy,profil_prawy] [--bez_drugiej_proby] ID ...
Wznawialne (gotowe pliki pośrednie są pomijane). Ostatnia linia: KONIEC_WERYFIKACJI.
"""
import sys as _sys_sc, pathlib as _pl_sc; _sys_sc.path.insert(0, str(_pl_sc.Path(__file__).resolve().parents[2])); from sciezki import sciezka, CODE as KOD_PROGRAMU  # noqa: E402,E401 – ścieżki: configs/sciezki.json (UI ⚙ Ścieżki)
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

C = KOD_PROGRAMU
sys.path.insert(0, str(C / "ui"))
from kroki import qwen, wspolne  # noqa: E402

KOL = C / "pipeline_postacie/kolejka.py"; T4 = C / "scripts/tekstury_4w"
PY = str(sciezka("python_trellis", wymagana=True)); COMFY = str(sciezka("python_comfyui", wymagana=True))
OUT = Path(os.environ.get("PIPELINE_OUT") or wspolne.output()); KAT = OUT / "05_tekstury" / "4widoki"
wspolne.output = lambda: OUT                      # pliki tymczasowe i logi usługi Qwen w tym samym folderze output
PROG_IOU = 0.98                                   # jak profile_partia.py
SEED2 = 7

a = sys.argv[1:]
WIDOKI = tuple(a[a.index("--widoki") + 1].split(",")) if "--widoki" in a else ("profil_lewy", "profil_prawy")
DRUGA = "--bez_drugiej_proby" not in a
_w = {a[i + 1] for i, x in enumerate(a) if x == "--widoki" and i + 1 < len(a)}
IDS = [x for x in a if not x.startswith("--") and x not in _w]

# prompt i funkcje porównania z kolejka.py (bez zmian w pliku autora; jak profile_kolejka.py)
_src = KOL.read_text(); _ns = {"__name__": "kolejka_glowa", "__file__": str(KOL)}
sys.argv = [str(KOL)]
exec(compile(_src[:_src.index('log(f"postaci:')], str(KOL), "exec"), _ns)
PROMPT = _ns["PROMPT"]; np = _ns["np"]; cv2 = _ns["cv2"]


def log(t):
    print(time.strftime("%H:%M:%S"), t, flush=True)


def uruchom(cmd, env=None):
    r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, env=env)
    return r.returncode, r.stdout, r.stderr


def _wyrownaj(x, y):
    """Jak profile_kolejka.py (3.11.2026): środek ramki sylwetki x na środek ramki sylwetki y przed porównaniem."""
    mx, my = _ns["maska"](x), _ns["maska"](y)
    if not mx.any() or not my.any():
        return x
    ya, xa = np.where(mx); yb, xb = np.where(my)
    dx = (xb.min() + xb.max()) / 2 - (xa.min() + xa.max()) / 2; dy = (yb.min() + yb.max()) / 2 - (ya.min() + ya.max()) / 2
    return cv2.warpAffine(x, np.float32([[1, 0, dx], [0, 1, dy]]), (x.shape[1], x.shape[0]), borderValue=(255, 255, 255))


def kierunek(src: Path, render: Path, wyj: Path) -> dict:
    """Kontrola kierunku jak w kolejka.py + wyrównanie z profile_kolejka.py; zapis <wyj> w dobrym kierunku."""
    g = cv2.imread(str(src), cv2.IMREAD_COLOR); r = cv2.imread(str(render), cv2.IMREAD_COLOR); odw = cv2.flip(g, 1)
    pokrycie = max(_ns["iou"](_wyrownaj(g, r), r), _ns["iou"](_wyrownaj(odw, r), r))
    if pokrycie < _ns["PROG_IOU"]:
        return {"odrzucona": True, "iou": round(pokrycie, 3)}
    tak, nie = _ns["dopasowanie"](_wyrownaj(g, r), r), _ns["dopasowanie"](_wyrownaj(odw, r), r)
    watpliwe = abs(tak - nie) < _ns["PROG_MARGINES"]; zmiana = not watpliwe and nie > tak
    cv2.imwrite(str(wyj), odw if zmiana else g)
    return {"bez_zmian": round(tak, 3), "odwrocona": round(nie, 3), "iou": round(pokrycie, 3),
            "operacja": "lustro" if zmiana else "bez_zmian", "watpliwe": bool(watpliwe)}


def dopasuj(K: Path, v: str, src: Path, przyrostek: str) -> dict:
    """Krok 3 z profile_partia.py: upscale x4 (3060) -> wypełnienie tła -> rejestracja do wzorca bryły; zwraca IoU sylwetki."""
    W = K / "weryfikacja"; W.mkdir(exist_ok=True)
    p4 = W / f"{v}{przyrostek}_4k.png"
    if not p4.exists():
        tmp = W / "_upscale"; tmp.mkdir(exist_ok=True)
        kod, o, e = uruchom([COMFY, "-I", T4 / "upscale.py", tmp, src], env={**wspolne.env_narzedzi(CUDA_VISIBLE_DEVICES="2")})
        wyn = tmp / f"{src.stem}_4k.png"
        if not wyn.exists():
            wyn = next(iter(sorted(tmp.glob("*.png"))), None)
        if wyn is None:
            return {"iou": None, "blad": "upscale: " + (e or o)[-300:]}
        shutil.move(str(wyn), p4); shutil.rmtree(tmp, ignore_errors=True)
    wy = W / f"{v}{przyrostek}_wyp.png"
    if not wy.exists():
        kod, o, e = uruchom([COMFY, "-I", T4 / "wypelnij.py", p4, wy])
        if not wy.exists():
            return {"iou": None, "blad": "wypełnienie: " + (e or o)[-300:]}
    kod, o, e = uruchom([PY, "-I", T4 / "rejestruj_widok.py", K / f"wzorzec_{v}.png", p4, wy, W / f"{v}{przyrostek}_rej.png", "x", "--wiersze"])
    linia = next((l for l in o.splitlines() if l.startswith("@@")), None)
    if not linia:
        return {"iou": None, "blad": "rejestracja: " + (e or o)[-300:]}
    return {"iou": json.loads(linia[3:])["iou"], "rej": str(W / f"{v}{przyrostek}_rej.png")}


log(f"weryfikacja profili (próg {PROG_IOU:.0%}, druga próba seed {SEED2}: {'tak' if DRUGA else 'nie'}): {len(IDS)} postaci, widoki {WIDOKI}")
wynik = {}
for nr, ID in enumerate(IDS, 1):
    K = KAT / wspolne.slug(ID); Q = K / "qwen_boki"; wynik[ID] = {}
    for v in WIDOKI:
        src = Q / f"{v}_qwen_ok.png" if (Q / f"{v}_qwen_ok.png").exists() else Q / f"{v}_qwen.png"
        if not src.exists() or not (K / f"wzorzec_{v}.png").exists():
            wynik[ID][v] = {"iou": None, "blad": "brak profilu z Qwena albo wzorca bryły", "ok": False}
            log(f"[{nr}/{len(IDS)}] {ID} / {v}: brak profilu albo wzorca"); continue
        d = dopasuj(K, v, src, "")
        wynik[ID][v] = {"seed": 42, "plik": src.name, **d, "ok": (d.get("iou") or 0) >= PROG_IOU}
        log(f"[{nr}/{len(IDS)}] {ID} / {v}: pokrycie {d.get('iou')}" + (f" BŁĄD {d['blad']}" if d.get("blad") else ""))

slabe = [(ID, v) for ID in IDS for v in WIDOKI if not wynik[ID][v]["ok"] and wynik[ID][v].get("plik")]
if DRUGA and slabe:
    log(f"=== druga próba Qwena (seed {SEED2}): {len(slabe)} profili poniżej {PROG_IOU:.0%} ===")
    (OUT / "logi").mkdir(exist_ok=True)
    qwen.USLUGA.uruchom(log)
    try:
        for n, (ID, v) in enumerate(slabe, 1):
            Q = KAT / wspolne.slug(ID) / "qwen_boki"
            if (Q / f"{v}_qwen_s{SEED2}.png").exists():
                continue
            t = time.monotonic()
            try:
                qwen._wywolaj(PROMPT[v], 896, 1024, 20, 2.5, SEED2, [str(Q / f"render_{v}.png"), str(Q / "referencja_przod_tyl.png")],
                              Q, f"{v}_qwen_s{SEED2}", {"rodzaj": "edit"}, lambda k, n_: None)
                log(f"[{n}/{len(slabe)}] {ID} / {v} (seed {SEED2}): {time.monotonic() - t:.0f} s")
            except Exception as e:  # noqa: BLE001
                log(f"[{n}/{len(slabe)}] BŁĄD Qwen {ID} / {v}: {e}")
    finally:
        qwen.USLUGA.zatrzymaj(log)
    for ID, v in slabe:
        K = KAT / wspolne.slug(ID); Q = K / "qwen_boki"; s7 = Q / f"{v}_qwen_s{SEED2}.png"
        if not s7.exists():
            wynik[ID][v]["druga_proba"] = {"blad": "brak wyniku Qwena"}; continue
        kier = kierunek(s7, Q / f"render_{v}.png", Q / f"{v}_qwen_ok_s{SEED2}.png")
        if kier.get("odrzucona"):
            wynik[ID][v]["druga_proba"] = {"kierunek": kier, "iou": None}
            log(f"{ID} / {v} seed {SEED2}: odrzucony przy kontroli kierunku (pokrycie {kier['iou']})"); continue
        d = dopasuj(K, v, Q / f"{v}_qwen_ok_s{SEED2}.png", f"_s{SEED2}")
        wynik[ID][v]["druga_proba"] = {"kierunek": kier, **d}
        stare = wynik[ID][v].get("iou") or 0
        log(f"{ID} / {v} seed {SEED2}: pokrycie {d.get('iou')} (seed 42: {wynik[ID][v].get('iou')})")
        if (d.get("iou") or 0) > stare:                  # zostaje lepsza próba
            if (Q / f"{v}_qwen_ok.png").exists():
                shutil.move(str(Q / f"{v}_qwen_ok.png"), Q / f"{v}_qwen_ok_s42.png")
            shutil.copy2(Q / f"{v}_qwen_ok_s{SEED2}.png", Q / f"{v}_qwen_ok.png")
            wynik[ID][v].update(seed=SEED2, iou=d["iou"], ok=d["iou"] >= PROG_IOU, wybrana="seed 7")
            k = wspolne.czytaj_json(Q / "kierunek.json"); k[v] = {**kier, "seed": SEED2}; wspolne.zapisz_json(Q / "kierunek.json", k)

for ID in IDS:
    wspolne.zapisz_json(KAT / wspolne.slug(ID) / "qwen_boki" / "weryfikacja_iou.json", {"prog": PROG_IOU, **wynik[ID]})
zbiorczy = {**wspolne.czytaj_json(OUT / "05_tekstury" / "weryfikacja_iou.json"), **wynik}
wspolne.zapisz_json(OUT / "05_tekstury" / "weryfikacja_iou.json", zbiorczy)

# arkusz: render bryły | przyjęty profil | nałożenie po rejestracji, z ID i pokryciem
wiersze = []
for ID in IDS:
    Q = KAT / wspolne.slug(ID) / "qwen_boki"
    for v in WIDOKI:
        w = wynik[ID][v]; kafle = []
        rej = (w.get("druga_proba") or {}).get("rej") if w.get("seed") == SEED2 else w.get("rej")
        for n, p in (("render", Q / f"render_{v}.png"), ("profil", Q / f"{v}_qwen_ok.png"), ("rejestracja", Path(rej) if rej else None)):
            o = cv2.imread(str(p), cv2.IMREAD_COLOR) if p and p.exists() else None
            o = np.full((512, 448, 3), 200, np.uint8) if o is None else cv2.resize(o, (448, 512), interpolation=cv2.INTER_AREA)
            cv2.putText(o, f"{ID} {v} {n}", (6, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 0, 255), 2); kafle.append(o)
        pas = np.full((40, 448 * 3, 3), 255, np.uint8)
        opis = f"pokrycie {w.get('iou')} (seed {w.get('seed')}) – {'OK' if w.get('ok') else 'PONIZEJ 98%'}" + (f"; {w['blad']}" if w.get("blad") else "")
        cv2.putText(pas, opis[:120], (6, 26), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 140, 0) if w.get("ok") else (0, 0, 200), 2)
        wiersze.append(np.vstack([np.hstack(kafle), pas]))
for n in range(0, len(wiersze), 20):
    cv2.imwrite(str(OUT / "05_tekstury" / f"arkusz_weryfikacji_{n // 20 + 1:02d}.jpg"), np.vstack(wiersze[n:n + 20]), [cv2.IMWRITE_JPEG_QUALITY, 88])
ok = sum(w["ok"] for d in wynik.values() for w in d.values()); ile = sum(len(d) for d in wynik.values())
log(f"przeszło {ok}/{ile} profili (pokrycie ≥ {PROG_IOU:.0%}); arkusz: 05_tekstury/arkusz_weryfikacji_01.jpg")
print("KONIEC_WERYFIKACJI", flush=True)
