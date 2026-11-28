"""Karta 5: skleja oteksturowane części w jeden model, matowi, przypina szkielet z karty 4, robi podgląd i zapisuje.

    blender --background --factory-startup --python sklej_czesci.py -- --wyjscie <katalog> --id <id> \
        --czesci glowa=glowa_tex.glb tulow=tulow_tex.glb ... [--rig rig.glb] [--format glb fbx] [--polysk 0.05]

- części: jeden obiekt, wierzchołki na cięciach scalone (geometria identyczna jak przed cięciem), materiał per część
  `M_<id>__<czesc>`; `--czesci caly=plik.glb` dla modelu teksturowanego w całości,
- matowienie (matowy.py): szorstkość >= 1-polysk, metaliczność <= polysk,
- `--rig`: wagi kości przeniesione z siatki karty 4 (ta sama geometria – po najbliższym wierzchołku), obiekt podpięty
  pod armaturę (Root/Hips…), bez zmian w kościach,
- podglad.png (4 strony, Cycles CPU), raport.json + „@@ {json}”.
"""
import argparse
import json
import math
import os
import sys
import time
from pathlib import Path

import bpy
import bmesh
import mathutils

sys.path.insert(0, str(Path(__file__).resolve().parent))
from matowy import zmatow  # noqa: E402

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
p = argparse.ArgumentParser()
p.add_argument("--wyjscie", required=True)
p.add_argument("--id", required=True)
p.add_argument("--czesci", nargs="+", required=True, help="nazwa=plik.glb")
p.add_argument("--rig", help="GLB ze szkieletem z karty 4")
p.add_argument("--format", nargs="+", choices=["glb", "fbx"], default=["glb", "fbx"])
p.add_argument("--polysk", type=float, default=0.05)
a = p.parse_args(argv)
cel = Path(a.wyjscie)
cel.mkdir(parents=True, exist_ok=True)
start = time.monotonic()
raport = {"id": a.id, "czesci": {}}


bpy.ops.wm.read_factory_settings(use_empty=True)
obiekty = []
for wpis in a.czesci:
    nazwa, plik = wpis.split("=", 1)
    przed = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=plik)
    for o in set(bpy.data.objects) - przed:
        if o.type == "MESH":
            o.name = nazwa
            for m in o.data.materials:
                if m:
                    m.name = f"M_{a.id}__{nazwa}"           # podwójne _ oddziela id od nazwy części (reka_L ma własne _)
            obiekty.append(o)
            raport["czesci"][nazwa] = {"trojkaty": sum(len(pg.vertices) - 2 for pg in o.data.polygons), "material": f"M_{a.id}__{nazwa}"}
        else:
            bpy.data.objects.remove(o, do_unlink=True)
if not obiekty:
    sys.exit("nie wczytano żadnej części")
bpy.ops.object.select_all(action="DESELECT")
for o in obiekty:
    o.select_set(True)
bpy.context.view_layer.objects.active = obiekty[0]
if len(obiekty) > 1:
    bpy.ops.object.join()
obj = bpy.context.view_layer.objects.active
obj.name = a.id
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
bm = bmesh.new()
bm.from_mesh(obj.data)
n0 = len(bm.verts)
bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
bm.to_mesh(obj.data)
bm.free()
raport["scalone_na_cieciach"] = n0 - len(obj.data.vertices)
raport["trojkaty"] = sum(len(pg.vertices) - 2 for pg in obj.data.polygons)
raport["wymiary_m"] = [round(v, 3) for v in obj.dimensions]
raport["matowosc"] = {"polysk_max": a.polysk, "materialy": zmatow(a.polysk)}

# ---------- szkielet z karty 4: wagi po najbliższym wierzchołku (ta sama geometria), obiekt pod armaturą ----------
arm = None
if a.rig:
    przed = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=a.rig)
    nowe = set(bpy.data.objects) - przed
    arm = next((o for o in nowe if o.type == "ARMATURE"), None)
    zrodlo = next((o for o in nowe if o.type == "MESH" and any(m.type == "ARMATURE" for m in o.modifiers)), None)
    if arm is not None:
        for pb in arm.pose.bones:                 # kulka SkinTokens jako własny kształt kości – inaczej wraca w eksporcie
            pb.custom_shape = None
    for o in nowe:
        if o not in (arm, zrodlo):
            bpy.data.objects.remove(o, do_unlink=True)
    for me_ in [m for m in bpy.data.meshes if m.users == 0]:
        bpy.data.meshes.remove(me_)
    if arm is None or zrodlo is None:
        raport["szkielet"] = "brak w pliku rig – model bez szkieletu"
    else:
        zrodlo.modifiers.clear()
        zrodlo.parent = None
        bpy.ops.object.select_all(action="DESELECT")
        zrodlo.select_set(True)
        bpy.context.view_layer.objects.active = zrodlo
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
        bpy.context.view_layer.objects.active = obj
        mod = obj.modifiers.new("wagi", "DATA_TRANSFER")
        mod.object = zrodlo
        mod.use_vert_data = True
        mod.data_types_verts = {"VGROUP_WEIGHTS"}
        mod.vert_mapping = "NEAREST"
        mod.layers_vgroup_select_src = "ALL"
        mod.layers_vgroup_select_dst = "NAME"
        for g in zrodlo.vertex_groups:
            obj.vertex_groups.new(name=g.name)
        bpy.ops.object.datalayout_transfer(modifier=mod.name)
        bpy.ops.object.modifier_apply(modifier=mod.name)
        bez_wag = sum(1 for v in obj.data.vertices if not any(g.weight > 0 for g in v.groups))
        obj.parent = arm
        obj.matrix_parent_inverse = arm.matrix_world.inverted()
        am = obj.modifiers.new("Armature", "ARMATURE")
        am.object = arm
        bpy.data.objects.remove(zrodlo, do_unlink=True)
        raport["szkielet"] = {"kosci": len(arm.data.bones), "korzen": next(b.name for b in arm.data.bones if b.parent is None), "bez_wag": bez_wag}

# ---------- zapis ----------
bpy.ops.object.select_all(action="DESELECT")
obj.select_set(True)
if arm is not None:
    arm.select_set(True)
pliki = {}
if "glb" in a.format:
    pth = cel / f"{a.id}.glb"
    bpy.ops.export_scene.gltf(filepath=str(pth), export_format="GLB", use_selection=True)
    pliki["glb"] = pth.name
if "fbx" in a.format:
    pth = cel / f"{a.id}.fbx"
    bpy.ops.export_scene.fbx(filepath=str(pth), use_selection=True, apply_unit_scale=True, apply_scale_options="FBX_SCALE_UNITS",
                             path_mode="COPY", embed_textures=True, axis_forward="-Y", axis_up="Z", add_leaf_bones=False)
    pliki["fbx"] = pth.name
raport["pliki"] = {k: {"plik": v, "mb": round((cel / v).stat().st_size / 1e6, 1)} for k, v in pliki.items()}

# ---------- podgląd z 4 stron (Cycles CPU) ----------
sc = bpy.context.scene
sc.render.engine = "CYCLES"
sc.cycles.device = "CPU"
sc.cycles.samples = 24
sc.cycles.use_denoising = True
sc.render.resolution_x = sc.render.resolution_y = 512
sc.view_settings.view_transform = "Standard"
sc.world = bpy.data.worlds.new("tlo")
sc.world.use_nodes = True
sc.world.node_tree.nodes["Background"].inputs[0].default_value = (0.75, 0.75, 0.75, 1)
sc.world.node_tree.nodes["Background"].inputs[1].default_value = 0.8
slonce = bpy.data.objects.new("slonce", bpy.data.lights.new("slonce", "SUN"))
slonce.data.energy = 3.0
slonce.rotation_euler = (math.radians(50), 0, math.radians(30))
sc.collection.objects.link(slonce)
kam = bpy.data.objects.new("kamera", bpy.data.cameras.new("kamera"))
sc.collection.objects.link(kam)
sc.camera = kam
kam.data.type = "ORTHO"
pts = [obj.matrix_world @ v.co for v in obj.data.vertices]
mn = mathutils.Vector([min(q[i] for q in pts) for i in range(3)])
mx = mathutils.Vector([max(q[i] for q in pts) for i in range(3)])
srodek, rozmiar = (mn + mx) / 2, max(mx - mn)
kam.data.ortho_scale = rozmiar * 1.15
if arm is not None:
    arm.hide_render = True
klatki = []
for nazwa, kier in (("przod", (0, -1, 0)), ("bok", (1, 0, 0)), ("tyl", (0, 1, 0)), ("gora", (0, 0, 1))):
    kam.location = srodek + mathutils.Vector(kier) * rozmiar * 3
    kam.rotation_euler = (0, 0, 0) if nazwa == "gora" else (srodek - kam.location).to_track_quat("-Z", "Y").to_euler()
    sciezka = str(cel / f"_podglad_{nazwa}.png")
    sc.render.filepath = sciezka
    bpy.ops.render.render(write_still=True)
    klatki.append(sciezka)
W = 512
plotno = bpy.data.images.new("podglad", W * 4, W)
piksele = [0.0] * (W * 4 * W * 4)
for i, sciezka in enumerate(klatki):
    im = bpy.data.images.load(sciezka)
    px = list(im.pixels)
    for y in range(W):
        s0 = (y * W * 4 + i * W) * 4
        piksele[s0:s0 + W * 4] = px[y * W * 4:(y + 1) * W * 4]
    bpy.data.images.remove(im)
    os.remove(sciezka)
plotno.pixels = piksele
plotno.filepath_raw = str(cel / "podglad.png")
plotno.file_format = "PNG"
plotno.save()
raport["czas_s"] = round(time.monotonic() - start, 1)
(cel / "raport.json").write_text(json.dumps(raport, indent=2, ensure_ascii=False))
print("@@ " + json.dumps(raport, ensure_ascii=False))
