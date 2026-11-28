"""Okno podglądu modelu (UI: „Obejrzyj w 3D”): import GLB po starcie okna (importer glTF z armaturą potrzebuje pełnego
kontekstu okna – przy imporcie w trakcie startu urywa się po kuli kości), bez kul kości, materiały, kadr na model.
    blender --factory-startup --python podglad_glb.py -- model.glb"""
import sys

import bpy

glb = sys.argv[sys.argv.index("--") + 1]


def wczytaj():
    okno = bpy.context.window_manager.windows[0]
    area = next((a for a in okno.screen.areas if a.type == "VIEW_3D"), None)
    if area is None:
        return 0.2
    region = next(r for r in area.regions if r.type == "WINDOW")
    with bpy.context.temp_override(window=okno, screen=okno.screen, area=area, region=region):
        bpy.ops.import_scene.gltf(filepath=glb)
        for o in bpy.data.objects:
            if o.type == "ARMATURE":
                for pb in o.pose.bones:
                    pb.custom_shape = None            # importer glTF daje każdej kości kulę – zasłania model
                o.show_in_front = True
        for c in list(bpy.data.collections):
            if c.name.startswith("glTF_not_exported"):
                for o in list(c.objects):
                    bpy.data.objects.remove(o, do_unlink=True)
                bpy.data.collections.remove(c)
        for o in list(bpy.data.objects):
            if o.type == "MESH" and o.name.startswith("Icosphere"):
                bpy.data.objects.remove(o, do_unlink=True)
        for s in area.spaces:
            if s.type == "VIEW_3D":
                s.shading.type = "MATERIAL"
        bpy.ops.view3d.view_all(center=True)
    return None


bpy.ops.wm.read_homefile(use_empty=True)
bpy.app.timers.register(wczytaj, first_interval=0.5)
