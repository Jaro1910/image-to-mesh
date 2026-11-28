"""Podgląd dopasowania widoków: wiersz na widok – wzorzec (render bryły) | zdjęcie wpasowane przed kolorem | po kolorze | różnica sylwetek.
    podglad_dopasowania.py <katalog_4widoki_postaci> <ID>   -> <katalog>/podglad_widoki.jpg
"""
import json
import sys

import cv2
import numpy as np

K, ID = sys.argv[1], sys.argv[2]
W = ("przod", "tyl", "profil_lewy", "profil_prawy", "gora", "dol")
S = 420
wiersze = []
for v in W:
    wz = cv2.imread(f"{K}/wzorzec_{v}.png", cv2.IMREAD_UNCHANGED)
    if wz is None:
        continue
    a = wz[..., 3:4] / 255.0
    rgb = (wz[..., :3] * a + 255 * (1 - a)).astype(np.uint8)
    po = cv2.imread(f"{K}/{v}_rej.png")
    przed = cv2.imread(f"{K}/{v}_rej_przed_kolorem.png")
    if przed is None:
        przed = po
    odl = cv2.imread(f"{K}/{v}_rej_odl.png", cv2.IMREAD_GRAYSCALE)
    mz = (odl > 0) if odl is not None else np.zeros(wz.shape[:2], bool)
    roz = ((mz ^ (wz[..., 3] > 128)) * 255).astype(np.uint8)
    # maskowanie zdjęcia sylwetką renderu – tak trafi na bryłę
    mr = (wz[..., 3] > 128)[..., None]
    po_m = np.where(mr, po, 255).astype(np.uint8); przed_m = np.where(mr, przed, 255).astype(np.uint8)
    kafle = [cv2.resize(x, (S, S), interpolation=cv2.INTER_AREA) for x in (rgb, przed_m, po_m, cv2.cvtColor(roz, cv2.COLOR_GRAY2BGR))]
    pas = np.hstack(kafle)
    cv2.putText(pas, f"{ID} {v}: wzorzec | przed kolorem | po kolorze | roznica sylwetek", (8, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 0), 2)
    wiersze.append(pas)
out = np.vstack(wiersze)
cv2.imwrite(f"{K}/podglad_widoki.jpg", out, [cv2.IMWRITE_JPEG_QUALITY, 85])
print("@@", json.dumps({"podglad_widoki": f"{K}/podglad_widoki.jpg", "wiersze": len(wiersze)}))
