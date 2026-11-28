"""Podgląd oteksturowanej postaci do oceny w karcie 5: przód | bok | tył obok siebie (Cycles CPU – bez karty graficznej,
można równolegle z Qwenem / TRELLIS), 1500×800.

    blender --background --factory-startup --python podglad_postaci.py -- --wejscie <postac.glb> --wyjscie <podglad.png>

Na stdout „@@ {json}”: trójkąty, wysokość.
"""
import argparse
import json
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
p = argparse.ArgumentParser()
p.add_argument("--wejscie", required=True)
p.add_argument("--wyjscie", required=True)
a = p.parse_args(argv)

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=a.wejscie)
for o in list(bpy.data.objects):        # kształty kości z importu GLB – nie są częścią postaci
    if o.type == "MESH" and o.parent is None and not any(m.type == "ARMATURE" for m in o.modifiers):
        bpy.data.objects.remove(o, do_unlink=True)
sc = bpy.context.scene
bpy.context.view_layer.update()
siatki = [o for o in sc.objects if o.type == "MESH"]
pts = [o.matrix_world @ Vector(c) for o in siatki for c in o.bound_box]
h = max(p.z for p in pts)
sc.render.engine = "CYCLES"; sc.cycles.device = "CPU"; sc.cycles.samples = 16
sc.render.resolution_x, sc.render.resolution_y = 500, 800
sc.render.image_settings.file_format = "PNG"
sc.world = bpy.data.worlds.new("swiat"); sc.world.use_nodes = True
tlo = next(n for n in sc.world.node_tree.nodes if n.type == "BACKGROUND"); tlo.inputs[0].default_value = (0.8, 0.8, 0.8, 1)
cam = bpy.data.objects.new("kamera", bpy.data.cameras.new("kamera")); sc.collection.objects.link(cam); sc.camera = cam
cam.data.type = "ORTHO"; cam.data.ortho_scale = h * 1.1
kadry = []
for n, kat in (("przod", 0), ("bok", math.pi / 2), ("tyl", math.pi)):
    cam.location = (5 * math.sin(kat), -5 * math.cos(kat), h / 2); cam.rotation_euler = (math.pi / 2, 0, kat)
    sc.render.filepath = f"{a.wyjscie}.{n}.png"
    bpy.ops.render.render(write_still=True)
    im = bpy.data.images.load(sc.render.filepath)
    kadry.append(np.array(im.pixels[:], np.float32).reshape(800, 500, 4))
    bpy.data.images.remove(im)
    os.remove(sc.render.filepath)
calosc = np.hstack(kadry)
wy = bpy.data.images.new("podglad", calosc.shape[1], calosc.shape[0], alpha=True)
wy.pixels.foreach_set(calosc.ravel())
wy.filepath_raw = a.wyjscie; wy.file_format = "PNG"; wy.save()
print("@@ " + json.dumps({"trojkaty": sum(len(f.vertices) - 2 for o in siatki for f in o.data.polygons),
                          "wysokosc_m": round(h, 3)}), flush=True)
