"""Moduł ganku pod wymiary docelowe: (opcja) położenie najdłuższej osi na X, dłuższy bok poziomy wg manifestu, skala osobno w każdej
osi do wymiarów W×D×H (cm), piwot: 'rog' = dolny róg min X/Y/Z (jak ściany, lico -Y), 'srodek' = środek podstawy.
    blender -b --factory-startup --python przygotuj_modul.py -- <mesh.glb> <wy.glb> <ID> <W> <D> <H> <rog|srodek> <polozyc 0|1>"""
import bpy, sys, json, math
from mathutils import Vector, Matrix
a = sys.argv[sys.argv.index("--") + 1:]; we, wy, ID = a[:3]; W, D, H = (float(x) / 100 for x in a[3:6]); piwot = a[6]; polozyc = a[7] == "1"
bpy.ops.wm.read_factory_settings(use_empty=True); bpy.ops.import_scene.gltf(filepath=we)
ms = [o for o in bpy.data.objects if o.type == "MESH"]
for o in ms:
    mw = o.matrix_world.copy(); o.parent = None; o.matrix_world = mw
for o in bpy.data.objects: o.select_set(o.type == "MESH")
bpy.context.view_layer.objects.active = ms[0]; bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
for o in list(bpy.data.objects):
    if o.type != "MESH": bpy.data.objects.remove(o, do_unlink=True)
def wym():
    pk = [v.co for o in ms for v in o.data.vertices]
    mn = Vector([min(p[i] for p in pk) for i in range(3)]); mx = Vector([max(p[i] for p in pk) for i in range(3)]); return mn, mx
mn, mx = wym(); d = mx - mn
if polozyc and d.z >= max(d.x, d.y):
    for o in ms: o.data.transform(Matrix.Rotation(math.radians(90), 4, "Y"))
mn, mx = wym(); d = mx - mn
if (d.x >= d.y) != (W >= D):
    for o in ms: o.data.transform(Matrix.Rotation(math.radians(90), 4, "Z"))
mn, mx = wym(); d = mx - mn
S = Matrix.Diagonal((W / d.x, D / d.y, H / d.z, 1.0))
start = Vector((mn.x, mn.y, mn.z)) if piwot == "rog" else Vector(((mn.x + mx.x) / 2, (mn.y + mx.y) / 2, mn.z))
for o in ms:
    o.data.transform(Matrix.Translation(-start)); o.data.transform(S); o.data.update()
mn, mx = wym()
bpy.ops.export_scene.gltf(filepath=wy, export_format="GLB")
print("@@", json.dumps({"id": ID, "cel_cm": [W * 100, D * 100, H * 100], "wynik_cm": [round((mx[i] - mn[i]) * 100, 1) for i in range(3)], "min_cm": [round(v * 100, 1) for v in mn], "piwot": piwot,
                        "rozciagniecie": [round(W / d.x / (H / d.z), 2), round(D / d.y / (H / d.z), 2)]}, ensure_ascii=False))
