"""Rendery profili bryły (wzorce 4000×4000) -> obraz 896×1024 na białym tle, postać na 90 % wysokości (referencja dla Qwena)."""
import sys, json
import cv2, numpy as np
K = sys.argv[1]
for v in (sys.argv[2:] or ("profil_lewy", "profil_prawy")):
    r = cv2.imread(f"{K}/wzorzec_{v}.png", cv2.IMREAD_UNCHANGED)
    a = r[..., 3:4].astype(np.float32) / 255
    rgb = (r[..., :3] * a + 255 * (1 - a)).astype(np.uint8)
    ys, xs = np.where(r[..., 3] > 128)
    h = (ys.max() - ys.min()) / 0.9; w = h * 896 / 1024
    X0, Y0 = (xs.min() + xs.max()) / 2 - w / 2, (ys.min() + ys.max()) / 2 - h / 2; s = 1024 / h
    out = cv2.warpAffine(rgb, np.float32([[s, 0, -X0 * s], [0, s, -Y0 * s]]), (896, 1024), flags=cv2.INTER_AREA, borderValue=(255, 255, 255))
    cv2.imwrite(f"{K}/qwen_boki/render_{v}.png", out)
print("kadry ok")
