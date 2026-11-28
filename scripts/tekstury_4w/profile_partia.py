"""Profile postaci do tekstury z 4 widoków – partia (sprawdzenie skuteczności metody na wszystkich postaciach).

    envs/trellis2/bin/python scripts/tekstury_4w/profile_partia.py [ID ...]      (domyślnie wszystkie z configs/wzrost_postaci.json)

Na postać (<output>/05_tekstury/4widoki/<id>/):
  1. wzorce: render bryły ze szkieletem we wzroście (04_szkielet/<id>/<id>_wzrost.glb) z 4 stron (Blender w tle, Workbench)
  2. Qwen edit: profil lewy i prawy – obraz 1 render bryły z boku (poza, sylwetka), obraz 2 arkusz przód+tył (wygląd);
     20 kroków, cfg 2.5, seed 42
  3. upscale x4 (RealESRGAN, RTX 3060), wypełnienie tła, dopasowanie do wzorca (pokrycie sylwetki = IoU)
  4. profile z pokryciem < 98 % – druga próba Qwena (seed 7), zostaje lepsza
  5. raport.json + arkusze podglądu (render | Qwen) do oceny
Wznawialne: gotowe pliki są pomijane. Karty: Qwen 3090 + 3080 – nic innego nie może wtedy na nich pracować.
"""
import sys as _sys_sc, pathlib as _pl_sc; _sys_sc.path.insert(0, str(_pl_sc.Path(__file__).resolve().parents[2])); from sciezki import sciezka, CODE as KOD_PROGRAMU  # noqa: E402,E401 – ścieżki: configs/sciezki.json (UI ⚙ Ścieżki)
import json
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "ui"))
from kroki import qwen, szkielet, wspolne  # noqa: E402

TU = Path(__file__).resolve().parent
PY = str(wspolne.CODE / "envs/trellis2/bin/python")
COMFY = str(sciezka("python_comfyui", wymagana=True))
WZROST = {k: v for k, v in json.loads(wspolne.sc("tabela_wzrostu").read_text()).items() if not k.startswith("_")}
OUT = wspolne.output()
KAT = OUT / "05_tekstury" / "4widoki"
PROMPT = ("Keep image 1 exactly as it is: the same side view, pose, outline and framing. "
          "Only change the colors and textures to match the person in image 2.")
import os
WIDOKI_6 = bool(os.environ.get("WIDOKI_6"))
PROFILE = ("profil_lewy", "profil_prawy") + (("gora",) if WIDOKI_6 else ())
PROMPT_GD = {"gora": ("Keep image 1 exactly as it is: the same top-down view of the standing person seen from directly above, the same outline and framing. "
                      "Only change the colors and textures to match the person in image 2.")}
PROG_IOU = 0.98


def log(t):
    print(time.strftime("%H:%M:%S"), t, flush=True)


def uruchom(cmd, env=None):
    r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, env=env)
    return r.returncode, r.stdout, r.stderr


rigi = {d["manifest_id"]: d["id"] for d in szkielet.wyniki() if d.get("manifest_id") in WZROST}
ids = [rigi[m] for m in (sys.argv[1:] or WZROST) if m in rigi]
log(f"postaci: {len(ids)}")
czasy = {"wzorce": 0.0, "qwen": 0.0, "dopasowanie": 0.0}

# 1. wzorce + kadry profili (przed Qwenem – Blender w tle na karcie, póki wolna)
t = time.monotonic()
for nr, i in enumerate(ids, 1):
    K = KAT / i
    if not (K / "wzorzec_profil_prawy.png").exists():
        kod, o, e = uruchom([wspolne.BLENDER, "-b", "--factory-startup", "--python", wspolne.CODE / "scripts/blender/wzorce_postaci.py",
                             "--", "--rig", OUT / "04_szkielet" / i / f"{i}_wzrost.glb", "--wyjscie", K, *(["--gora_dol"] if WIDOKI_6 else [])])
        if kod:
            log(f"[{nr}/{len(ids)}] BŁĄD wzorców {i}: {e[-300:]}")
            continue
    if not (K / "qwen_boki" / "render_profil_prawy.png").exists():
        (K / "qwen_boki").mkdir(parents=True, exist_ok=True)
        uruchom([PY, "-I", TU / "kadr_profili.py", K, *PROFILE])
czasy["wzorce"] = time.monotonic() - t
log(f"=== wzorce: {czasy['wzorce']:.0f} s ===")


def qwen_profile(lista, seed, przyrostek):
    """lista: [(id, widok)] – generuje <widok>_qwen<przyrostek>.png."""
    if not lista:
        return
    t0 = time.monotonic()
    qwen.USLUGA.uruchom(log)
    for nr, (i, v) in enumerate(lista, 1):
        K = KAT / i / "qwen_boki"
        if (K / f"{v}_qwen{przyrostek}.png").exists():
            continue
        t = time.monotonic()
        try:
            qwen._wywolaj(PROMPT_GD.get(v, PROMPT), 896, 1024, 20, 2.5, seed, [str(K / f"render_{v}.png"), str(OUT / "01_qwen/generate" / f"{i}.png")],
                          K, f"{v}_qwen{przyrostek}", {"rodzaj": "edit"}, lambda k, n: None)
            log(f"[{nr}/{len(lista)}] {i} / {v} (seed {seed}): {time.monotonic() - t:.0f} s")
        except Exception as e:  # noqa: BLE001
            log(f"[{nr}/{len(lista)}] BŁĄD Qwen {i} / {v}: {e}")
    qwen.USLUGA.zatrzymaj(log)
    czasy["qwen"] += time.monotonic() - t0


def dopasuj(i, v, przyrostek):
    """upscale + wypełnienie + dopasowanie profilu; zwraca IoU sylwetki (albo None)."""
    K = KAT / i
    src = K / "qwen_boki" / f"{v}_qwen{przyrostek}.png"
    if not src.exists():
        return None
    p4 = K / f"{v}_qwen{przyrostek}_4k.png"
    if not p4.exists():
        uruchom([COMFY, "-I", TU / "upscale.py", K, src], env={**wspolne.env_narzedzi(CUDA_VISIBLE_DEVICES=2)})
    wy = K / f"{v}_qwen{przyrostek}_wyp.png"
    if not wy.exists():
        uruchom([COMFY, "-I", TU / "wypelnij.py", p4, wy])
    kod, o, e = uruchom([PY, "-I", TU / "rejestruj_widok.py", K / f"wzorzec_{v}.png", p4, wy, K / f"{v}_rej{przyrostek}.png", "x", "--wiersze"])
    linia = next((l for l in o.splitlines() if l.startswith("@@")), None)
    return json.loads(linia[3:])["iou"] if linia else None


# 2. Qwen – wszystkie profile, seed 42
qwen_profile([(i, v) for i in ids for v in PROFILE], 42, "")

# 3. dopasowanie i pokrycie
raport = {}
t = time.monotonic()
for nr, i in enumerate(ids, 1):
    raport[i] = {v: {"iou": dopasuj(i, v, ""), "seed": 42} for v in PROFILE}
    log(f"[{nr}/{len(ids)}] {i}: " + ", ".join(f"{v} {raport[i][v]['iou']}" for v in PROFILE))
czasy["dopasowanie"] += time.monotonic() - t

# 4. druga próba dla słabych profili
slabe = [(i, v) for i in ids for v in PROFILE if (raport[i][v]["iou"] or 0) < PROG_IOU]
log(f"=== druga próba (seed 7): {len(slabe)} profili ===")
qwen_profile(slabe, 7, "_s7")
t = time.monotonic()
for i, v in slabe:
    iou2 = dopasuj(i, v, "_s7")
    raport[i][v]["druga_proba"] = iou2
    if iou2 is not None and iou2 > (raport[i][v]["iou"] or 0):
        raport[i][v].update(iou=iou2, seed=7)
czasy["dopasowanie"] += time.monotonic() - t

# 5. raport + arkusze podglądu
iou = [raport[i][v]["iou"] or 0 for i in ids for v in PROFILE]
podsum = {"postaci": len(ids), "profili": len(iou), "iou_ponad_98": sum(x >= PROG_IOU for x in iou),
          "iou_ponizej_95": sum(x < 0.95 for x in iou), "czasy_s": {k: round(v) for k, v in czasy.items()}}
# raport dopisywany (partie po kilka postaci – przygotuj_postac.py czyta z niego wybraną próbę każdej postaci)
poprzedni = wspolne.czytaj_json(KAT / "raport_profili.json").get("postacie", {})
wspolne.zapisz_json(KAT / "raport_profili.json", {"podsumowanie": podsum, "postacie": {**poprzedni, **raport}})
uruchom([PY, "-I", "-c", f"""
import cv2, json, numpy as np
from pathlib import Path
K = Path({str(KAT)!r}); r = {{i: d for i, d in json.loads((K / 'raport_profili.json').read_text())['postacie'].items() if i in {ids!r}}}
wiersze = []
for i, d in r.items():
    kafle = []
    for v in ('profil_lewy', 'profil_prawy'):
        prz = '' if d[v]['seed'] == 42 else '_s7'
        a = cv2.imread(str(K / i / 'qwen_boki' / f'render_{{v}}.png')); b = cv2.imread(str(K / i / 'qwen_boki' / f'{{v}}_qwen{{prz}}.png'))
        if a is None or b is None: continue
        a, b = cv2.resize(a, (224, 256)), cv2.resize(b, (224, 256))
        cv2.putText(b, f"{{d[v]['iou']}}", (5, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 255), 2)
        kafle += [a, b]
    if len(kafle) == 4:
        w = np.hstack(kafle); cv2.putText(w, i, (5, 250), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 0, 0), 2); wiersze.append(w)
for s in range(0, len(wiersze), 6):
    cv2.imwrite(str(K / f'arkusz_profili_{{s // 6 + 1:02d}}.jpg'), np.vstack(wiersze[s:s + 6]))
"""])
log(f"KONIEC – {json.dumps(podsum, ensure_ascii=False)}")
