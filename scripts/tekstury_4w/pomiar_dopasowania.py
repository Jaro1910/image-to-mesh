"""Pomiar dopasowania wszystkich postaci przed obróbką: dla każdego widoku i wariantu grafiki maska sylwetki wpasowana w sylwetkę bryły
tym samym przekształceniem co rejestruj_widok.py (bez rozciągania), pokrycie (IoU). Wynik: _prep/pomiar_dopasowania.json, ranking od najgorszych."""
import sys as _sys_sc, pathlib as _pl_sc; _sys_sc.path.insert(0, str(_pl_sc.Path(__file__).resolve().parents[2])); from sciezki import sciezka, CODE as KOD_PROGRAMU  # noqa: E402,E401 – ścieżki: configs/sciezki.json (UI ⚙ Ścieżki)
import json, sys
from multiprocessing import Pool
from pathlib import Path
import cv2, numpy as np
from scipy import ndimage
cv2.setNumThreads(1)
OUT = Path(__import__("os").environ.get("PIPELINE_OUT") or str(sciezka("output_domyslny", wymagana=True))); B = OUT / "05_tekstury/4widoki"; Q = 4
WIDOKI = ("przod", "tyl", "profil_lewy", "profil_prawy", "gora", "dol")
def maska(p):
    a = cv2.imread(str(p)); a = cv2.resize(a, (a.shape[1] // Q, a.shape[0] // Q), interpolation=cv2.INTER_AREA)
    bg = np.median(a[:50, :50].reshape(-1, 3), 0); j = np.abs(a.astype(int) - bg).sum(2) < 60
    l, _ = ndimage.label(j); br = np.unique(np.concatenate([l[0], l[-1], l[:, 0], l[:, -1]])); m = ~np.isin(l, br[br > 0])
    l, n = ndimage.label(m); return (l == 1 + int(np.argmax(ndimage.sum(m, l, range(1, n + 1))))).astype(np.uint8)
def iou(mr, mz):
    def rama(m): y, x = np.where(m); return x.min(), x.max(), y.min(), y.max()
    a0, a1, b0, b1 = rama(mr); c0, c1, d0, d1 = rama(mz); s = (d1 - d0) / (b1 - b0)
    g = lambda m, y0, y1: np.where(m[y0:y0 + int(0.3 * (y1 - y0))])[1].mean()
    A = np.array([[s, 0, g(mz, d0, d1) - s * g(mr, b0, b1)], [0, s, d0 - s * b0]], np.float32)
    bl = lambda m: cv2.GaussianBlur(m.astype(np.float32), (0, 0), 3)
    try:
        _, A2 = cv2.findTransformECC(bl(mr), bl(mz), A.copy(), cv2.MOTION_AFFINE, (cv2.TERM_CRITERIA_EPS | cv2.TERM_CRITERIA_COUNT, 200, 1e-5), None, 5)
        if abs(np.linalg.det(A2[:, :2]) / s ** 2 - 1) < 0.15: A = A2
    except cv2.error: pass
    w = cv2.warpAffine(mz, A, (mr.shape[1], mr.shape[0]), flags=cv2.INTER_NEAREST | cv2.WARP_INVERSE_MAP) > 0; r = mr > 0
    return float((w & r).sum() / max((w | r).sum(), 1))
def postac(ID):
    s = ID.lower().replace("-", "_"); K = B / s; R = {"id": ID, "slug": s, "widoki": {}, "zrodla": {}}
    for v in WIDOKI:
        wz = cv2.imread(str(K / f"wzorzec_{v}.png"), cv2.IMREAD_UNCHANGED)[..., 3]; mr = (cv2.resize(wz, (wz.shape[1] // Q, wz.shape[0] // Q), interpolation=cv2.INTER_AREA) > 128).astype(np.uint8)
        st = [f"{ID}_{v}"] if v in ("przod", "tyl") else [x for x in (f"{v}_qwen", f"{v}_qwen_s7") if (K / f"{x}_4k.png").exists()]
        naj = (-1, None)
        for t in st:
            m = maska(K / f"{t}_4k.png")
            warianty = [m] + ([cv2.rotate(m, cv2.ROTATE_180)] if v in ("gora", "dol") else [])
            i = max(iou(mr, x) for x in warianty)
            if i > naj[0]: naj = (i, t)
        R["widoki"][v] = round(naj[0], 3); R["zrodla"][v] = naj[1]
    R["srednia"] = round(float(np.mean(list(R["widoki"].values()))), 3); return R
if __name__ == "__main__":
    ids = sorted(p.name[:-10] for p in (OUT / "postacie_zatwierdzone").glob("*_przod.png")); ids = [i for i in ids if i not in sys.argv[1:]]
    with Pool(12) as p: wyn = p.map(postac, ids, chunksize=1)
    wyn.sort(key=lambda r: r["srednia"]); (OUT / "_prep/pomiar_dopasowania.json").write_text(json.dumps(wyn, ensure_ascii=False, indent=1))
    for r in wyn[:8] + wyn[-2:]: print(r["id"], r["srednia"], r["widoki"])
    print("liczba", len(wyn), "mediana", float(np.median([r["srednia"] for r in wyn])))
