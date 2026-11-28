# Bryła TripoSG (sama geometria) -> postać do tekstury z 4 widoków. Exec w żywym Blenderze. Wejście: ID, PLIK, WZROST, WY (katalog).
# 1. scena txs_<ID>, import, redukcja do ~200 tys. trójkątów, wzrost WZROST, podstawa z=0, środek XY w 0
# 2. UV (smart project)
# 3. wzorce: render ortho 2000 px/m, kadr 2x2 m, środek z=0,89 (jak wzorce_postaci.py) -> WY/wzorzec_<widok>.png (sylwetka)
import math
import time
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector

t0 = time.monotonic()
wy = Path(WY); wy.mkdir(parents=True, exist_ok=True)
for s in [s for s in bpy.data.scenes if s.name == f"txs_{ID}"]:
    for ob in list(s.objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    bpy.data.scenes.remove(s)
sc = bpy.data.scenes.new(f"txs_{ID}"); bpy.context.window.scene = sc
przed = set(bpy.data.objects)
bpy.ops.import_scene.gltf(filepath=PLIK)
o = next(x for x in bpy.data.objects if x not in przed and x.type == "MESH"); o.name = ID
for x in [x for x in bpy.data.objects if x not in przed and x != o]:
    bpy.data.objects.remove(x, do_unlink=True)
for ob in bpy.context.view_layer.objects:
    ob.select_set(False)
o.select_set(True); bpy.context.view_layer.objects.active = o
d = o.modifiers.new("redukcja", "DECIMATE"); d.ratio = min(1.0, 200000 / len(o.data.polygons))
bpy.ops.object.modifier_apply(modifier=d.name)
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
co = np.empty(len(o.data.vertices) * 3, np.float32); o.data.vertices.foreach_get("co", co); co = co.reshape(-1, 3)
s = WZROST / np.ptp(co[:, 2])
c = np.array([(co[:, 0].max() + co[:, 0].min()) / 2, (co[:, 1].max() + co[:, 1].min()) / 2, co[:, 2].min()])
o.data.transform(Matrix.Scale(s, 4) @ Matrix.Translation(Vector((-c).tolist())))
o.data.update()
T = {"redukcja": time.monotonic() - t0}
t = time.monotonic()
bpy.ops.object.mode_set(mode="EDIT"); bpy.ops.mesh.select_all(action="SELECT")
bpy.ops.uv.smart_project(angle_limit=math.radians(66), island_margin=0.002)
bpy.ops.object.mode_set(mode="OBJECT")
T["uv"] = time.monotonic() - t
t = time.monotonic()
mat = bpy.data.materials.new(f"{ID}_szary"); o.data.materials.clear(); o.data.materials.append(mat)
cam = bpy.data.objects.new("kamera", bpy.data.cameras.new("kamera")); sc.collection.objects.link(cam)
cam.data.type = "ORTHO"; cam.data.ortho_scale = 2.0; sc.camera = cam
sc.render.resolution_x = sc.render.resolution_y = 4000; sc.render.resolution_percentage = 100
sc.render.engine = "BLENDER_WORKBENCH"; sc.display.shading.light = "STUDIO"; sc.display.shading.color_type = "SINGLE"
sc.render.film_transparent = True; sc.view_settings.view_transform = "Standard"
sc.render.image_settings.file_format = "PNG"; sc.render.image_settings.color_mode = "RGBA"
for n, (loc, rz) in {"przod": ((0, -3, 0.89), 0), "tyl": ((0, 3, 0.89), math.pi),
                     "profil_lewy": ((3, 0, 0.89), math.pi / 2), "profil_prawy": ((-3, 0, 0.89), -math.pi / 2)}.items():
    cam.location = loc; cam.rotation_euler = (math.pi / 2, 0, rz)
    sc.render.filepath = str(wy / f"wzorzec_{n}.png")
    bpy.ops.render.render(write_still=True)
bpy.data.objects.remove(cam, do_unlink=True)
T["wzorce"] = time.monotonic() - t
WYNIK = {"trojkaty": len(o.data.polygons), "wzrost": round(float(WZROST), 3), "czasy_s": {k: round(v, 1) for k, v in T.items()}}
