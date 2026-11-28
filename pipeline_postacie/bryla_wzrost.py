"""Bryła mesh.glb we właściwym wzroście (stopy na z = 0, x i y bez zmian) + wzorce w kadrze skryptów tekstury: 4000×4000, kadr 2 m (wyższa postać: większy),
dół kadru na z = -0,11, kolor z tekstury TRELLIS, bez światła.

    blender -b --factory-startup --python bryla_wzrost.py -- <mesh.glb> <wzrost_m> <katalog> <wyjscie.glb>

Wynik: <wyjscie.glb>, <katalog>/wzorzec_{przod,tyl,profil_lewy,profil_prawy,gora}.png, kadr.json
"""
import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Matrix

GLB, WZROST, K, WY = sys.argv[sys.argv.index("--") + 1:][:4]
WZROST = float(WZROST); K = Path(K); K.mkdir(parents=True, exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=GLB)
sc = bpy.context.scene; bpy.context.view_layer.update()
o = max((x for x in sc.objects if x.type == "MESH"), key=lambda x: len(x.data.vertices))
o.parent = None
mw = o.matrix_world.copy(); o.data.transform(mw); o.matrix_world = Matrix.Identity(4)
zs = [v.co.z for v in o.data.vertices]; z0, z1 = min(zs), max(zs); s = WZROST / (z1 - z0)
o.data.transform(Matrix.Translation((0, 0, -z0))); o.data.transform(Matrix.Scale(s, 4))
o.data.update()
for x in list(bpy.data.objects):
    if x is not o:
        bpy.data.objects.remove(x, do_unlink=True)
for x in sc.objects:
    x.select_set(x == o)
bpy.context.view_layer.objects.active = o
bpy.ops.export_scene.gltf(filepath=WY, export_format="GLB", use_selection=True)
KADR = 2.0 if WZROST <= 1.85 else math.ceil((WZROST + 0.15) * 10 - 1e-6) / 10
SZ = KADR / 2 - 0.11
cam = bpy.data.objects.new("kamera", bpy.data.cameras.new("kamera")); sc.collection.objects.link(cam)
cam.data.type = "ORTHO"; cam.data.ortho_scale = KADR; sc.camera = cam
sc.render.resolution_x = sc.render.resolution_y = 4000; sc.render.resolution_percentage = 100
sc.render.engine = "BLENDER_WORKBENCH"
sc.display.shading.light = "FLAT"; sc.display.shading.color_type = "TEXTURE"
sc.render.film_transparent = True; sc.view_settings.view_transform = "Standard"
sc.render.image_settings.file_format = "PNG"; sc.render.image_settings.color_mode = "RGBA"
WIDOKI = {"przod": ((0, -3, SZ), (math.pi / 2, 0, 0)), "tyl": ((0, 3, SZ), (math.pi / 2, 0, math.pi)),
          "profil_lewy": ((3, 0, SZ), (math.pi / 2, 0, math.pi / 2)), "profil_prawy": ((-3, 0, SZ), (math.pi / 2, 0, -math.pi / 2)),
          "gora": ((0, 0, SZ + 3), (0, 0, 0))}
for n, (loc, rot) in WIDOKI.items():
    cam.location = loc; cam.rotation_euler = rot
    sc.render.filepath = str(K / f"wzorzec_{n}.png")
    bpy.ops.render.render(write_still=True)
(K / "kadr.json").write_text(json.dumps({"kadr_m": KADR, "wzrost_m": WZROST, "skala": s}))
print("@@ bryla", WY, "kadr", KADR, "skala", s)
