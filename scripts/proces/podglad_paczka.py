"""Podgląd paczki w oknie Blendera (karty UI): obiekty w rzędzie, z ID nad każdym.

    blender --python podglad_paczka.py -- <paczka.json>
paczka.json: {"elementy": [{"plik": glb|blend, "etykieta": "ID ...", "wzrost_m": opc., "size_cm": [W,D,H] opc.}],
              "odstep_m": 1.9 (min.), "ukryj_szkielet": true, "odtwarzaj": true}
glb: import; z wzrost_m – skala do wysokości, z size_cm – skala jednakowa mieszcząca w wysokości i długości (jak w karcie 3).
blend: dołączane szkielety i siatki podpięte pod szkielet (sceny podglad_ruchow.blend z karty 6 – animacja zachowana).
Siatki-znaczniki (< 100 wierzchołków, bez szkieletu) pomijane."""
import json
import sys

import bpy
from mathutils import Vector

P = json.load(open(sys.argv[sys.argv.index("--") + 1]))
bpy.ops.object.select_all(action="SELECT"); bpy.ops.object.delete()
x = 0.0; koniec = 1; ODST = float(P.get("odstep_m", 1.9))


def podpiete(o):
    return o.type == "ARMATURE" or (o.type == "MESH" and (o.parent is not None or any(m.type == "ARMATURE" for m in o.modifiers)
                                                          or len(o.data.vertices) >= 100))


for e in P["elementy"]:
    if e["plik"].endswith(".blend"):
        with bpy.data.libraries.load(e["plik"], link=False) as (src, dst):
            dst.objects = list(src.objects)
        nowe = [o for o in dst.objects if o is not None and podpiete(o)]
        for o in nowe:
            bpy.context.scene.collection.objects.link(o)
    else:
        q = set(bpy.data.objects); bpy.ops.import_scene.gltf(filepath=e["plik"]); bpy.context.view_layer.update()
        nowe = list(set(bpy.data.objects) - q)
        for o in nowe:
            if o.type == "MESH" and not podpiete(o):
                bpy.data.objects.remove(o, do_unlink=True)
        nowe = [o for o in nowe if o.name in bpy.data.objects]
    bpy.context.view_layer.update()
    korz = [o for o in nowe if o.parent is None]
    b = [o.matrix_world @ Vector(c) for o in nowe if o.type == "MESH" for c in o.bound_box]
    if not b:
        continue
    d = [max(v[i] for v in b) - min(v[i] for v in b) for i in range(3)]
    s = 1.0
    if e.get("wzrost_m"):
        s = e["wzrost_m"] / d[2]
    elif e.get("size_cm"):
        W, D, H = (v / 100 for v in e["size_cm"]); s = min(H / d[2], max(W, D) / max(d[0], d[1]))
    for o in korz:
        o.scale = o.scale * s
    bpy.context.view_layer.update()
    b = [o.matrix_world @ Vector(c) for o in nowe if o.type == "MESH" for c in o.bound_box]
    mn = Vector([min(v[i] for v in b) for i in range(3)]); mx = Vector([max(v[i] for v in b) for i in range(3)])
    for o in korz:
        o.location += Vector((x - mn.x, -(mn.y + mx.y) / 2, -mn.z))
        if o.animation_data and o.animation_data.action:
            koniec = max(koniec, int(o.animation_data.action.frame_range[1]))
        if o.type == "ARMATURE" and P.get("ukryj_szkielet", True):
            o.hide_set(True)
    wym = f"\n{round((mx.x - mn.x) * 100)} x {round((mx.y - mn.y) * 100)} x {round((mx.z - mn.z) * 100)} cm" if e.get("size_cm") or e.get("pokaz_wymiary") else ""
    bpy.ops.object.text_add(location=(x, 0, (mx.z - mn.z) + .15)); t = bpy.context.object
    t.data.body = e["etykieta"] + wym; t.data.size = .12; t.rotation_euler = (1.5708, 0, 0)
    x += max(mx.x - mn.x, ODST * 0.5) + ODST * 0.5
sc = bpy.context.scene; sc.frame_start = 1; sc.frame_end = koniec; sc.render.fps = 30
for w in bpy.context.window_manager.windows:
    for a in w.screen.areas:
        if a.type == "VIEW_3D":
            a.spaces.active.shading.type = "MATERIAL"; a.spaces.active.clip_end = 1000
            with bpy.context.temp_override(window=w, area=a, region=next(r for r in a.regions if r.type == "WINDOW")):
                bpy.ops.object.select_all(action="SELECT"); bpy.ops.view3d.view_axis(type="FRONT"); bpy.ops.view3d.view_selected(); bpy.ops.object.select_all(action="DESELECT")
            if P.get("odtwarzaj", True) and koniec > 1:
                with bpy.context.temp_override(window=w, area=a):
                    bpy.ops.screen.animation_play()
            break
print("@@ wczytane", len(P["elementy"]))
