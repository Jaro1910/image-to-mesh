"""Qwen edit: profil lewy, profil prawy i góra dla wskazanych postaci, ze sprawdzeniem kierunku każdej grafiki. Dół pomijany.

    envs/trellis2/bin/python pipeline_postacie/kolejka.py [--rendery] [--profile] [--seed N] ID ...

Na postać (05_tekstury/4widoki/<id>/):
  wzorzec_*.png, kadr.json             rendery mesh.glb z kolorem, 4000×4000
  qwen_boki/render_<widok>.png         referencja 896×1024 (obraz 1); obraz 2 = qwen_boki/referencja_przod_tyl.png (referencja.py)
  qwen_boki/<widok>_qwen.png + .json   surowy wynik Qwena, nigdy nie zmieniany
  qwen_boki/<widok>_qwen_ok.png        wynik w dobrym kierunku (profil: lustro, góra: obrót 180°)
  qwen_boki/kierunek.json              wynik sprawdzenia; "watpliwe": true = grafika bez zmian, decyzja autora; "odrzucona": true = brak _ok
Wznawialne: gotowe pliki są pomijane. Ostatnia linia wydruku: KONIEC_KOLEJKI.
"""
import sys as _sys_sc, pathlib as _pl_sc; _sys_sc.path.insert(0, str(_pl_sc.Path(__file__).resolve().parents[1])); from sciezki import sciezka, CODE as KOD_PROGRAMU  # noqa: E402,E401 – ścieżki: configs/sciezki.json (UI ⚙ Ścieżki)
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

import cv2
import numpy as np

CODE = KOD_PROGRAMU
sys.path.insert(0, str(CODE / "ui"))
from kroki import qwen, wspolne  # noqa: E402

OUT = Path(__import__("os").environ.get("PIPELINE_OUT") or str(sciezka("output_domyslny", wymagana=True)))   # folder output z programu (UI) albo domyślny
KAT = OUT / "05_tekstury" / "4widoki"
TU = Path(__file__).resolve().parent
wspolne.log_plik = lambda n: (OUT / "logi").joinpath(f"{n}.log")        # log usługi w folderze roboczym
A = sys.argv[1:]; TYLKO_RENDERY = "--rendery" in A
SEED = int(A[A.index("--seed") + 1]) if "--seed" in A else 42
IDS = [x for x in A if x.startswith(("NPC-", "TL-", "IS-"))]
WIDOKI = ("profil_lewy", "profil_prawy")
PROG_MARGINES = 0.02        # mniejsza różnica dopasowań = kierunek wątpliwy
ZATWIERDZONE = ({(ID, v) for ID in ("NPC-GL-01", "NPC-GL-02", "NPC-GL-03", "NPC-MAZ-02") for v in ("profil_lewy", "profil_prawy")} - {("NPC-GL-01", "profil_lewy")}) | {("NPC-GL-02", "gora"), ("NPC-MAZ-02", "gora")}        # autor 1.11.2026: bez ponownego generowania i sprawdzania
PROG_IOU = 0.6              # mniejsze pokrycie sylwetki renderu = grafika odrzucona, bez oceny kierunku
PROMPT_PROFIL = ("Image 1 shows a character in side profile with blurry textures. Using image 2 as the reference, apply fixed and detailed textures to the profile in image 1, "
                 "keeping its position, dimensions and orientation. The image must mainain exact position and layout of image 1. keep the same color tone and light ballance as on picture 2 "
                 "make sure character is facing same direction as reference image 1.")
PROMPT_GORA = ("Image 1 shows a character seen directly from top with broken textures. The camera is above the head, the top of the head is in the center, the arms extend to the left and right edges, "
               "the nose points towards the bottom of the composition. Using image 2 as the reference, apply fixed and detailed textures to the broken view in image 1, keeping its position, dimensions and orientation. "
               "The image must maintain exact position and layout of image 1. Keep the same color tone and light balance as on picture 2.")
PROMPT = {"profil_lewy": PROMPT_PROFIL, "profil_prawy": PROMPT_PROFIL, "gora": PROMPT_GORA}


def log(t):
    print(time.strftime("%H:%M:%S"), t, flush=True)


def kadr(K, v):
    """Wzorzec 4000×4000 -> 896×1024 na białym tle, cała postać w kadrze, 90 % większego wymiaru."""
    r = cv2.imread(str(K / f"wzorzec_{v}.png"), cv2.IMREAD_UNCHANGED)
    a = r[..., 3:4].astype(np.float32) / 255
    rgb = (r[..., :3] * a + 255 * (1 - a)).astype(np.uint8)
    ys, xs = np.where(r[..., 3] > 128)
    s = 0.9 * min(1024 / (ys.max() - ys.min() + 1), 896 / (xs.max() - xs.min() + 1))
    X0, Y0 = (xs.min() + xs.max()) / 2 - 448 / s, (ys.min() + ys.max()) / 2 - 512 / s
    cv2.imwrite(str(K / "qwen_boki" / f"render_{v}.png"), cv2.warpAffine(rgb, np.float32([[s, 0, -X0 * s], [0, s, -Y0 * s]]), (896, 1024), flags=cv2.INTER_AREA, borderValue=(255, 255, 255)))


def maska(o):
    return np.any(o < 235, axis=2)


def iou(a, b):
    ma, mb = maska(a), maska(b)
    return float((ma & mb).sum() / max((ma | mb).sum(), 1))


def dopasowanie(a, b):
    """Zgodność dwóch obrazów: IoU sylwetek + korelacja jasności na części wspólnej, 0..1."""
    ma, mb = maska(a), maska(b); w = ma & mb
    if not w.any():
        return 0.0
    iou = w.sum() / (ma | mb).sum()
    x, y = cv2.cvtColor(a, cv2.COLOR_BGR2GRAY)[w].astype(np.float32), cv2.cvtColor(b, cv2.COLOR_BGR2GRAY)[w].astype(np.float32)
    kor = float(np.corrcoef(x, y)[0, 1]) if x.std() > 0 and y.std() > 0 else 0.0
    return float(iou * 0.5 + (kor + 1) / 2 * 0.5)


def sprawdz_kierunek(i, ID):
    Q = KAT / i / "qwen_boki"; wyn = {}
    for v in WIDOKI:
        src = Q / f"{v}_qwen.png"
        if (ID, v) in ZATWIERDZONE:         # przeniesione do zaakceptowane/<ID>/
            wyn[v] = {"zatwierdzone": True}; continue
        if not src.exists():
            wyn[v] = {"blad": "brak grafiki"}; continue
        g = cv2.imread(str(src), cv2.IMREAD_COLOR); r = cv2.imread(str(Q / f"render_{v}.png"), cv2.IMREAD_COLOR)
        odw = cv2.rotate(g, cv2.ROTATE_180) if v == "gora" else cv2.flip(g, 1)
        pokrycie = max(iou(g, r), iou(odw, r))
        if pokrycie < PROG_IOU:
            wyn[v] = {"odrzucona": True, "iou": round(pokrycie, 3)}; log(f"{ID} / {v}: ODRZUCONA, sylwetka nie pasuje do renderu, IoU {pokrycie:.3f}"); continue
        tak, nie = dopasowanie(g, r), dopasowanie(odw, r)
        watpliwe = abs(tak - nie) < PROG_MARGINES
        zmiana = not watpliwe and nie > tak
        cv2.imwrite(str(Q / f"{v}_qwen_ok.png"), odw if zmiana else g)
        wyn[v] = {"bez_zmian": round(tak, 3), "odwrocona": round(nie, 3), "iou": round(pokrycie, 3), "operacja": ("obrot180" if v == "gora" else "lustro") if zmiana else "bez_zmian", "watpliwe": bool(watpliwe)}
        log(f"{ID} / {v}: kierunek {wyn[v]}")
    wspolne.zapisz_json(Q / "kierunek.json", wyn)
    return wyn


def arkusz():
    """Render | surowy Qwen | wynik w kierunku, wiersz na widok, z ID."""
    w = []
    for ID in IDS:
        i = ID.lower().replace("-", "_"); Q = KAT / i / "qwen_boki"
        for v in WIDOKI:
            kafle = []
            for n, p in (("render", Q / f"render_{v}.png"), ("qwen", Q / f"{v}_qwen.png"), ("wynik", Q / f"{v}_qwen_ok.png")):
                o = cv2.imread(str(p), cv2.IMREAD_COLOR)
                o = np.full((512, 448, 3), 200, np.uint8) if o is None else cv2.resize(o, (448, 512), interpolation=cv2.INTER_AREA)
                cv2.putText(o, f"{ID} {v} {n}", (6, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 0, 255), 2); kafle.append(o)
            w.append(np.hstack(kafle))
    for n in range(0, len(w), 30):
        cv2.imwrite(str(OUT / "05_tekstury" / f"arkusz_widoki_qwen_{n // 30 + 1:02d}.jpg"), np.vstack(w[n:n + 30]), [cv2.IMWRITE_JPEG_QUALITY, 88])


log(f"postaci: {len(IDS)}: {IDS}, widoki: {WIDOKI}")
for ID in IDS:
    i = ID.lower().replace("-", "_"); K = KAT / i; (K / "qwen_boki").mkdir(parents=True, exist_ok=True)
    if not (K / "wzorzec_gora.png").exists():
        r = subprocess.run([str(wspolne.BLENDER), "-b", "--factory-startup", "--python", str(TU / "render_widoki.py"), "--", str(OUT / "02_model3d" / i / "mesh.glb"), str(K)], capture_output=True, text=True)
        if r.returncode or not (K / "wzorzec_gora.png").exists():
            log(f"BŁĄD renderu {ID}: {r.stderr[-300:]}"); sys.exit(1)
    for v in WIDOKI:
        kadr(K, v)
    log(f"rendery {ID}: ok")
if TYLKO_RENDERY:
    print("KONIEC_RENDEROW", flush=True); sys.exit(0)

(OUT / "logi").mkdir(exist_ok=True)
qwen.USLUGA.uruchom(log)
nr = 0; bledy = []
try:
    for ID in IDS:
        i = ID.lower().replace("-", "_"); Q = KAT / i / "qwen_boki"
        for v in WIDOKI:
            nr += 1
            if (Q / f"{v}_qwen.png").exists() or (ID, v) in ZATWIERDZONE:
                continue
            t = time.monotonic()
            try:
                qwen._wywolaj(PROMPT[v], 896, 1024, 20, 2.5, SEED, [str(Q / f"render_{v}.png"), str(Q / "referencja_przod_tyl.png")],
                              Q, f"{v}_qwen", {"rodzaj": "edit"}, lambda k, n: None)
                log(f"[{nr}/{len(IDS) * len(WIDOKI)}] {ID} / {v} (seed {SEED}): {time.monotonic() - t:.0f} s")
            except Exception as e:  # noqa: BLE001
                bledy.append(f"{ID}/{v}"); log(f"[{nr}/{len(IDS) * len(WIDOKI)}] BŁĄD Qwen {ID} / {v}: {e}")
finally:
    qwen.USLUGA.zatrzymaj(log)
wyn = {ID: sprawdz_kierunek(ID.lower().replace("-", "_"), ID) for ID in IDS}
wspolne.zapisz_json(OUT / "05_tekstury" / "kierunki_ostatnia_partia.json", wyn)
arkusz()
log(f"błędy Qwen: {bledy}")
print("KONIEC_KOLEJKI", flush=True)
