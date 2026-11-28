"""Render kontrolny bryły (przed pokazaniem autorowi): 4 ujęcia w jednym PNG – 3/4 z góry, 3/4 od spodu, z boku, z przodu.

    blender --background --factory-startup --python render_kontrolny.py -- --wejscie <model.glb> --wyjscie <plik.png> [--px 640]

Workbench z kolorem tekstury, tło jasnoszare; kamera ortogonalna dopasowana do bryły.
"""
import argparse
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
p = argparse.ArgumentParser()
p.add_argument("--wejscie", required=True)
p.add_argument("--wyjscie", required=True)
p.add_argument("--px", type=int, default=640)
a = p.parse_args(argv)

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=a.wejscie)
siatki = [o for o in bpy.data.objects if o.type == "MESH"]
pkt = [o.matrix_world @ Vector(r) for o in siatki for r in o.bound_box]
mn = Vector((min(v[i] for v in pkt) for i in range(3)))
mx = Vector((max(v[i] for v in pkt) for i in range(3)))
sr, rozm = (mn + mx) / 2, (mx - mn).length

sc = bpy.context.scene
sc.render.engine = "BLENDER_WORKBENCH"
sc.display.shading.light = "STUDIO"
sc.display.shading.color_type = "TEXTURE"
sc.display.shading.background_type = "VIEWPORT"
sc.display.shading.background_color = (0.82, 0.82, 0.84)
sc.render.resolution_x = sc.render.resolution_y = a.px
kam = bpy.data.objects.new("kamera", bpy.data.cameras.new("kamera"))
kam.data.type = "ORTHO"
kam.data.ortho_scale = rozm * 1.1
sc.collection.objects.link(kam)
sc.camera = kam

UJECIA = {"3/4 z góry": (1, -1, 0.8), "3/4 od spodu": (1, -1, -0.8), "z boku (+X)": (1, 0, 0.05), "z przodu (-Y)": (0, -1, 0.05)}
wyj = Path(a.wyjscie)
klatki = []
for i, (nazwa, k) in enumerate(UJECIA.items()):
    kier = Vector(k).normalized()
    kam.location = sr + kier * rozm * 2
    kam.rotation_euler = (-kier).to_track_quat("-Z", "Y").to_euler()
    sc.render.filepath = str(wyj.with_name(f"{wyj.stem}_{i}.png"))
    bpy.ops.render.render(write_still=True)
    klatki.append(sc.render.filepath)

# sklejenie 2 × 2
obrazy = [bpy.data.images.load(f) for f in klatki]
W = a.px
arkusz = bpy.data.images.new("arkusz", 2 * W, 2 * W)
px = [0.0] * (4 * W * W * 4)
for n, im in enumerate(obrazy):
    zr = list(im.pixels)
    ox, oy = (n % 2) * W, (1 - n // 2) * W
    for y in range(W):
        a0 = ((oy + y) * 2 * W + ox) * 4
        px[a0:a0 + W * 4] = zr[y * W * 4:(y + 1) * W * 4]
arkusz.pixels = px
arkusz.filepath_raw = str(wyj)
arkusz.file_format = "PNG"
arkusz.save()
for f in klatki:
    Path(f).unlink(missing_ok=True)
print("@@ render:", wyj, "wymiary_m:", [round(v, 3) for v in (mx - mn)], "ujęcia:", list(UJECIA))
