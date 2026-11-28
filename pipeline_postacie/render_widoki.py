"""Render bryły TRELLIS (mesh.glb, z kolorem, bez światła) do referencji Qwena, kamera ortograficzna, 4000×4000 RGBA.
Przód postaci = -Y. Profil lewy: przód w lewo, profil prawy: przód w prawo, góra: przód na dole kadru.

    blender -b --factory-startup --python render_widoki.py -- <mesh.glb> <katalog>

Wynik: <katalog>/wzorzec_{przod,tyl,profil_lewy,profil_prawy,gora}.png, kadr.json
"""
import json
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

GLB, WYJ = sys.argv[sys.argv.index("--") + 1:][:2]
WYJ = Path(WYJ); WYJ.mkdir(parents=True, exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=GLB)
sc = bpy.context.scene
bpy.context.view_layer.update()
pkt = [o.matrix_world @ v.co for o in sc.objects if o.type == "MESH" for v in o.data.vertices]
lo = Vector(min(p[i] for p in pkt) for i in range(3)); hi = Vector(max(p[i] for p in pkt) for i in range(3))
sr = (lo + hi) / 2; KADR = max(hi - lo) * 1.1
cam = bpy.data.objects.new("kamera", bpy.data.cameras.new("kamera")); sc.collection.objects.link(cam)
cam.data.type = "ORTHO"; cam.data.ortho_scale = KADR; cam.data.clip_end = 100; sc.camera = cam
sc.render.resolution_x = sc.render.resolution_y = 4000; sc.render.resolution_percentage = 100
sc.render.engine = "BLENDER_WORKBENCH"
sc.display.shading.light = "FLAT"; sc.display.shading.color_type = "TEXTURE"
sc.render.film_transparent = True; sc.view_settings.view_transform = "Standard"
sc.render.image_settings.file_format = "PNG"; sc.render.image_settings.color_mode = "RGBA"
D = 5 * KADR
WIDOKI = {"przod": ((sr.x, sr.y - D, sr.z), (math.pi / 2, 0, 0)), "tyl": ((sr.x, sr.y + D, sr.z), (math.pi / 2, 0, math.pi)),
          "profil_lewy": ((sr.x + D, sr.y, sr.z), (math.pi / 2, 0, math.pi / 2)), "profil_prawy": ((sr.x - D, sr.y, sr.z), (math.pi / 2, 0, -math.pi / 2)),
          "gora": ((sr.x, sr.y, sr.z + D), (0, 0, 0))}
for n, (loc, rot) in WIDOKI.items():
    cam.location = loc; cam.rotation_euler = rot
    sc.render.filepath = str(WYJ / f"wzorzec_{n}.png")
    bpy.ops.render.render(write_still=True)
(WYJ / "kadr.json").write_text(json.dumps({"kadr_m": KADR, "min": list(lo), "max": list(hi)}))
print("@@ wzorce", WYJ, "kadr", KADR)
