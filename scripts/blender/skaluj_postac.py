"""Postać ze szkieletem (karta 4) przeskalowana jednolicie do zadanego wzrostu – siatka i armature razem, skala zastosowana
(kości, wagi i pozycje bez zmian względnych). Przed eksportem do Unreala (karta 7).

    blender --background --factory-startup --python skaluj_postac.py -- --wejscie <rig.glb> --wyjscie <rig_wzrost.glb> --wzrost 1.62

Wysokość mierzona z siatek (min–max Z), stopy zostają na z = 0.
"""
import argparse
import sys

import bpy
from mathutils import Matrix, Vector

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
p = argparse.ArgumentParser()
p.add_argument("--wejscie", required=True)
p.add_argument("--wyjscie", required=True)
p.add_argument("--wzrost", type=float, required=True)
a = p.parse_args(argv)

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=a.wejscie)
for o in list(bpy.data.objects):        # kształty kości z importu GLB – nie są częścią postaci
    if o.type == "MESH" and o.parent is None and not any(m.type == "ARMATURE" for m in o.modifiers):
        bpy.data.objects.remove(o, do_unlink=True)
siatki = [o for o in bpy.data.objects if o.type == "MESH"]
z = [(o.matrix_world @ Vector(c)).z for o in siatki for c in o.bound_box]
przed = max(z) - min(z)
s = a.wzrost / przed
for o in [o for o in bpy.data.objects if o.parent is None]:
    o.matrix_world = Matrix.Scale(s, 4) @ o.matrix_world
bpy.ops.object.select_all(action="SELECT")
bpy.context.view_layer.objects.active = next(o for o in bpy.data.objects if o.type == "ARMATURE")
bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
z = [(o.matrix_world @ Vector(c)).z for o in siatki for c in o.bound_box]
bpy.ops.export_scene.gltf(filepath=a.wyjscie, export_format="GLB")
print(f"@@ wzrost {przed:.3f} -> {max(z) - min(z):.3f} m (skala {s:.4f})")
