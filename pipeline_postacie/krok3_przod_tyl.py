"""Przód i tył do tekstury (autor 1.11.2026): oryginalne grafiki, bez rozciągania i bez zmiany koloru; jedno przekształcenie całego
zdjęcia po sylwetce, na przodzie dosunięcie twarzy po czubku nosa. krok3_przod_tyl.py <katalog_postaci> <ID>
Wynik: przod_rej.png, tyl_rej.png (+_odl), podglad_nos.png; „@@ {json}”."""
import json, shutil, subprocess, sys
from pathlib import Path
import cv2, numpy as np
K = Path(sys.argv[1]); ID = sys.argv[2]; TU = Path(__file__).resolve().parent
nos = json.loads((K / "nos_przod.json").read_text()); R = {"id": ID}
for v, tryb in (("przod", ["--bez_glowy", "--twarz_punkty", "--nos", str(nos["u"]), str(nos["v"])]), ("tyl", ["--bez_glowy"])):
    wy = K / f"{v}_rej.png"
    r = subprocess.run([sys.executable, "-I", str(TU / "rejestruj_widok.py"), str(K / f"wzorzec_{v}.png"), str(K / f"{ID}_{v}_4k.png"), str(K / f"{ID}_{v}_wyp.png"), str(wy), *tryb], capture_output=True, text=True)
    l = next((x for x in r.stdout.splitlines() if x.startswith("@@")), None)
    if not l: print("@@", json.dumps({"id": ID, "blad": v, "stderr": r.stderr[-400:]})); sys.exit(1)
    d = json.loads(l[3:]); R[v] = {"iou": d["iou"], "twarz": d["twarz"], "przeswity": d["przeswity"]}
    shutil.copyfile(wy, K / f"{v}_rej_przed_kolorem.png")
wz = cv2.imread(str(K / "wzorzec_przod.png"), cv2.IMREAD_UNCHANGED); m = wz[..., 3] > 128; a = wz[..., :3].copy(); a[~m] = 255
b = cv2.imread(str(K / "przod_rej.png")); u, v = int(nos["u"]), int(nos["v"]); C = 260
for im, t in ((a, f"{ID} BRYLA"), (b, "grafika po dopasowaniu")):
    cv2.drawMarker(im, (u, v), (0, 255, 0), cv2.MARKER_CROSS, 40, 2)
ka = a[v - C:v + C, u - C:u + C].copy(); kb = b[v - C:v + C, u - C:u + C].copy()
for im, t in ((ka, f"{ID} BRYLA"), (kb, "grafika")): cv2.putText(im, t, (8, 30), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 255), 2)
cv2.imwrite(str(K / "podglad_nos.png"), np.hstack([ka, kb]))
print("@@", json.dumps(R, ensure_ascii=False))
