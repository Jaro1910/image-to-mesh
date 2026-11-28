"""Render kontrolny z wybranego kierunku (ortho, tło magenta – dziury widać od razu), np. zbliżenie zgięcia dachu.

    blender -b --factory-startup --python render_widok.py -- <glb> <png> <skala_m> <cel x y z> <kierunek x y z>

Kamera patrzy na `cel` z kierunku `kierunek` (od celu do kamery), szerokość kadru `skala_m`.
"""
import sys

import bpy
from mathutils import Vector

a = sys.argv[sys.argv.index("--") + 1:]
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=a[0])
sc = bpy.context.scene
sc.render.engine = "BLENDER_WORKBENCH"
sc.display.shading.light = "STUDIO"
sc.display.shading.color_type = "TEXTURE"
sc.display.shading.background_type = "VIEWPORT"
sc.display.shading.background_color = (1, 0, 1)
sc.render.resolution_x = sc.render.resolution_y = 900
k = bpy.data.objects.new("kamera", bpy.data.cameras.new("kamera"))
k.data.type = "ORTHO"
k.data.ortho_scale = float(a[2])
sc.collection.objects.link(k)
sc.camera = k
cel = Vector([float(x) for x in a[3:6]])
kier = Vector([float(x) for x in a[6:9]]).normalized()
k.location = cel + kier * 40
k.rotation_euler = (-kier).to_track_quat("-Z", "Y").to_euler()
k.data.clip_end = 100
sc.render.filepath = a[1]
bpy.ops.render.render(write_still=True)
