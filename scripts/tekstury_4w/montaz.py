"""Montaż poziomy obrazów z podpisami: montaz.py <wyjscie.png> <ID> <plik:podpis> ..."""
import sys
import cv2, numpy as np
wy, ID = sys.argv[1], sys.argv[2]; kafle = []
for a in sys.argv[3:]:
    p, t = a.rsplit(":", 1); im = cv2.imread(p)
    if im is None: continue
    hh = 700; im = cv2.resize(im, (int(im.shape[1] * hh / im.shape[0]), hh)); pas = np.full((34, im.shape[1], 3), 255, np.uint8)
    cv2.putText(pas, f"{ID} {t}", (6, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 0), 2); kafle.append(np.vstack([pas, im]))
cv2.imwrite(wy, np.hstack(kafle)); print("@@", wy)
