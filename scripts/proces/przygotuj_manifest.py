"""Przygotowanie bryły z manifestu uzupełnień pod eksport: obrót (opcja), skala jednakowa (leżące: wg długości; reszta: zmieści się
w wysokości i długości z manifestu), piwot w środku podstawy (z = 0), matowienie: szorstkość >= 0,9 (połysk <= 0,1).
    blender -b --factory-startup --python przygotuj.py -- <mesh.glb> <wyjscie.glb> <ID> <obrot_z_stopnie>"""
import sys as _sys_sc, pathlib as _pl_sc; _sys_sc.path.insert(0, str(_pl_sc.Path(__file__).resolve().parents[2])); from sciezki import sciezka, CODE as KOD_PROGRAMU  # noqa: E402,E401 – ścieżki: configs/sciezki.json (UI ⚙ Ścieżki)
import bpy, sys, json, re, math
sys.path.insert(0, str(KOD_PROGRAMU / "scripts/blender"))
from mathutils import Vector, Matrix
from matowy import zmatow
we, wy, ID, obrot = sys.argv[sys.argv.index("--") + 1:][:4]
import os
A = {a["id"]: a for a in json.load(open(os.environ["MANIFEST"]))["assets"]}
W, D, H = [float(v.replace(",", ".")) / 100 for v in re.findall(r"\d+(?:[.,]\d+)?", A[ID]["size_cm"])[:3]]
bpy.ops.wm.read_factory_settings(use_empty=True); bpy.ops.import_scene.gltf(filepath=we)
ms = [o for o in bpy.data.objects if o.type == "MESH"]
for o in bpy.data.objects: o.select_set(o.type == "MESH")
bpy.context.view_layer.objects.active = ms[0]
for o in ms:
    mw = o.matrix_world.copy(); o.parent = None; o.matrix_world = mw
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
for o in list(bpy.data.objects):
    if o.type != "MESH": bpy.data.objects.remove(o, do_unlink=True)
R = Matrix.Rotation(math.radians(float(obrot)), 4, "Z")
for o in ms: o.data.transform(R)
pk = [v.co for o in ms for v in o.data.vertices]
mn = Vector([min(p[i] for p in pk) for i in range(3)]); mx = Vector([max(p[i] for p in pk) for i in range(3)]); d = mx - mn
lezacy = False if len(sys.argv) > sys.argv.index("--") + 5 and sys.argv[sys.argv.index("--") + 5] == "jak_podglad" else H < max(W, D) / 3
s = max(W, D) / max(d.x, d.y) if lezacy else min(H / d.z, max(W, D) / max(d.x, d.y))
sr = Vector(((mn.x + mx.x) / 2, (mn.y + mx.y) / 2, mn.z))
for o in ms:
    o.data.transform(Matrix.Translation(-sr)); o.data.transform(Matrix.Scale(s, 4)); o.data.update()
r = zmatow(0.10)
bpy.ops.export_scene.gltf(filepath=wy, export_format="GLB")
print("@@", json.dumps({"id": ID, "manifest_cm": [W * 100, D * 100, H * 100], "wymiary_cm": [round(v * s * 100, 1) for v in d], "lezacy": lezacy, "obrot": float(obrot), "skala": round(s, 4)}, ensure_ascii=False))
