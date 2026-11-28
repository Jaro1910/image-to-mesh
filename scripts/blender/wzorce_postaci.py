"""Wzorce do tekstury z 4 widoków: render postaci (tekstura TRELLIS, bez światła) z przodu, z tyłu i z boków kamerą
ortograficzną 2000 px/m (kadr 2×2 m, środek na z = 0,89), 4000×4000 RGBA. Postać wyższa niż 1,85 m – kadr większy
(wzrost + 0,15 m w górę do 0,1 m, dół nadal na z = -0,11), zapisany w <katalog>/kadr.json dla rzutu (tekstura_warstwy.py).

    blender --background --factory-startup --python wzorce_postaci.py -- --rig <postac_wzrost.glb> --wyjscie <katalog>

Wynik: <katalog>/wzorzec_{przod,tyl,profil_lewy,profil_prawy}.png, kadr.json
"""
import argparse
import json
import math
import sys
from pathlib import Path

import bpy

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
p = argparse.ArgumentParser()
p.add_argument("--rig", required=True)
p.add_argument("--wyjscie", required=True)
p.add_argument("--gora_dol", action="store_true")
a = p.parse_args(argv)

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=a.rig)
for o in list(bpy.data.objects):        # kształty kości z importu GLB – nie są częścią postaci
    if o.type == "MESH" and o.parent is None and not any(m.type == "ARMATURE" for m in o.modifiers):
        bpy.data.objects.remove(o, do_unlink=True)
sc = bpy.context.scene
bpy.context.view_layer.update()
wzrost = max((o.matrix_world @ v.co).z for o in sc.objects if o.type == "MESH" for v in o.data.vertices)
KADR = 2.0 if wzrost <= 1.85 else math.ceil((wzrost + 0.15) * 10 - 1e-6) / 10
SZ = KADR / 2 - 0.11                                   # środek kadru w pionie (dół kadru na z = -0,11)
cam = bpy.data.objects.new("kamera", bpy.data.cameras.new("kamera")); sc.collection.objects.link(cam)
cam.data.type = "ORTHO"; cam.data.ortho_scale = KADR; sc.camera = cam
sc.render.resolution_x = sc.render.resolution_y = 4000; sc.render.resolution_percentage = 100
sc.render.engine = "BLENDER_WORKBENCH"
sc.display.shading.light = "FLAT"; sc.display.shading.color_type = "TEXTURE"
sc.render.film_transparent = True; sc.view_settings.view_transform = "Standard"
sc.render.image_settings.file_format = "PNG"; sc.render.image_settings.color_mode = "RGBA"
wyj = Path(a.wyjscie); wyj.mkdir(parents=True, exist_ok=True)
WIDOKI = {"przod": ((0, -3, SZ), (math.pi / 2, 0, 0)), "tyl": ((0, 3, SZ), (math.pi / 2, 0, math.pi)),
          "profil_lewy": ((3, 0, SZ), (math.pi / 2, 0, math.pi / 2)), "profil_prawy": ((-3, 0, SZ), (math.pi / 2, 0, -math.pi / 2))}
if "--gora_dol" in argv:        # widok z góry (kamera nad głową, góra obrazu = tył postaci); dół pominięty (autor 1.11.2026)
    WIDOKI["gora"] = ((0, 0, SZ + 3), (0, 0, 0))
for n, (loc, rot) in WIDOKI.items():
    cam.location = loc; cam.rotation_euler = rot
    sc.render.filepath = str(wyj / f"wzorzec_{n}.png")
    bpy.ops.render.render(write_still=True)
(wyj / "kadr.json").write_text(json.dumps({"kadr_m": KADR, "wzrost_m": round(wzrost, 3)}))
print("@@ wzorce", wyj, "kadr", KADR)
