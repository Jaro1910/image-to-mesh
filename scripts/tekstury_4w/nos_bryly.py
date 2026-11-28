# Czubek nosa bryły w pikselach wzorca przodu (kadr wzorce_postaci.py: 4000 px, KADR m, dół kadru na z = -0,11, x wyśrodkowane).
#     blender -b --factory-startup --python nos_bryly.py -- <wzrost.glb> <kadr_m> <wyjscie.json>
# Nos = najbardziej wysunięty do przodu (-Y) wierzchołek w środkowym pasie głowy (górne 16 % wysokości, |x - środek| < 4 % wzrostu).
import json
import sys

import bpy
import numpy as np

glb, kadr, wy = sys.argv[sys.argv.index("--") + 1:][:3]; KADR = float(kadr)
bpy.ops.wm.read_factory_settings(use_empty=True); bpy.ops.import_scene.gltf(filepath=glb); bpy.context.view_layer.update()
ms = [o for o in bpy.data.objects if o.type == "MESH" and len(o.data.vertices) >= 2000]
co = np.array([list(o.matrix_world @ v.co) for o in ms for v in o.data.vertices])
h = co[:, 2].max(); H = h - co[:, 2].min()
glowa = co[:, 2] > h - 0.16 * H
cx = float(np.median(co[glowa, 0]))
pas = glowa & (np.abs(co[:, 0] - cx) < 0.04 * H) & (co[:, 2] < h - 0.05 * H)     # bez czubka głowy/chusty
kand = co[pas] if pas.any() else co[glowa]
nos = kand[np.argmin(kand[:, 1])]
px = 4000.0 / KADR
u = (nos[0] + KADR / 2) * px; v = ((KADR - 0.11) - nos[2]) * px
json.dump({"nos_m": [round(float(x), 4) for x in nos], "u": round(float(u), 1), "v": round(float(v), 1), "wzrost_m": round(float(H), 3), "srodek_glowy_x": round(cx, 4)}, open(wy, "w"))
print("@@", json.dumps({"u": round(float(u), 1), "v": round(float(v), 1), "nos_m": [round(float(x), 3) for x in nos]}))
