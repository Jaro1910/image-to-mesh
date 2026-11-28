"""Etap `szkielet` (karta 4 UI), po SkinTokens: nazwy kości, kość Root, kontrola wag, poza testowa, zapis.

    blender --background --python szkielet_przygotuj.py -- --wejscie rig_surowy.glb --wyjscie <katalog> --id <id> \
        --typ czlowiek|zwierze|ptak|owad|pajak|ryba|inny [--format glb fbx]

Typy: czlowiek – nazwy Kimodo (SOMA); zwierze – czworonóg; ptak – pary lustrzane (Wing*, Leg*, Tail*); owad, pajak – pary nóg (Leg_L_1_01…); ryba (Spine*, Fin*).
Po nazwaniu (poza `inny`): kość Root w (0,0,0) jako rodzic dotychczasowego korzenia (Hips) – Unreal oczekuje jej do
retargetu i root motion. Raport: root_dodany, kosci (po dodaniu).
Wynik w <katalog>/: <id>.glb / <id>.fbx, poza.png (spoczynek przód/bok, poza testowa przód/bok – Cycles CPU), raport.
Poza testowa: każda gałąź szkieletu (dzieci kości rozgałęziających się) wygięta o 35° – od razu widać,
czy siatka idzie za kośćmi i czy nic się nie rwie.
"""
import argparse
import json
import math
import os
import sys
from pathlib import Path

import bpy
import mathutils

sys.path.insert(0, str(Path(__file__).resolve().parent))
from nazwy_kosci import dodaj_root, napraw_zwierze, nazwij, nazwij_palce, nazwij_ptak_pary, nazwij_ryba, nazwij_stawonog_pary, nazwij_zwierze  # noqa: E402

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
parser = argparse.ArgumentParser()
parser.add_argument("--wejscie", required=True)
parser.add_argument("--wyjscie", required=True)
parser.add_argument("--id", required=True)
parser.add_argument("--typ", choices=["czlowiek", "zwierze", "ptak", "owad", "pajak", "ryba", "inny"], default="inny")
parser.add_argument("--format", nargs="+", choices=["glb", "fbx"], default=["glb", "fbx"])
args = parser.parse_args(argv)
cel = Path(args.wyjscie)
cel.mkdir(parents=True, exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=args.wejscie)
arm = next((o for o in bpy.data.objects if o.type == "ARMATURE"), None)
if arm is None:
    sys.exit("w pliku nie ma szkieletu")
siatki = [o for o in bpy.data.objects if o.type == "MESH" and any(m.type == "ARMATURE" for m in o.modifiers)]
for pb in arm.pose.bones:                     # kulka SkinTokens = własny kształt kości; eksporter glTF zapisałby ją jako obiekt
    pb.custom_shape = None
for o in [o for o in bpy.data.objects if o.type == "MESH" and o not in siatki]:   # kulki-wskaźniki kości z importu
    bpy.data.objects.remove(o, do_unlink=True)
for me_ in [m for m in bpy.data.meshes if m.users == 0]:
    bpy.data.meshes.remove(me_)

raport = {"id": args.id, "zrodlo": args.wejscie, "typ": args.typ, "kosci": len(arm.data.bones)}
if args.typ == "czlowiek":
    try:
        raport["mapowanie_kosci"] = nazwij(arm)
        raport["nazwy"] = "Kimodo (SOMA)"
        palce, raport["uwagi_palce"] = nazwij_palce(arm)            # 28.11.2026: palce z nazwami SOMA – ruch obejmuje dłonie
        raport["mapowanie_kosci"].update(palce); raport["kosci_palcow"] = len(palce)
    except ValueError as e:
        raport["mapowanie_kosci"] = {}
        raport["nazwy"] = f"nie udało się: {e}"
elif args.typ in ("zwierze", "ptak", "owad", "pajak", "ryba"):
    pts = [m.matrix_world @ mathutils.Vector(c) for m in siatki for c in m.bound_box]
    z0, z1 = min(p.z for p in pts), max(p.z for p in pts)
    rozmiar = max(max(p[i] for p in pts) - min(p[i] for p in pts) for i in range(3))
    if args.typ == "ryba":                                  # szerokość siatki przy obu końcach rozstrzyga, gdzie głowa
        wierzch = [m.matrix_world @ m.data.vertices[i].co for m in siatki for i in range(0, len(m.data.vertices), max(1, len(m.data.vertices) // 20000))]
        nazwij_typ = lambda zmien=True: nazwij_ryba(arm, z0, rozmiar, wierzch, zmien=zmien)   # noqa: E731
    elif args.typ in ("ptak", "owad", "pajak"):
        mn = [min(p[i] for p in pts) for i in range(3)]
        mx = [max(p[i] for p in pts) for i in range(3)]

        def nazwij_typ(zmien=True):                         # uwaga = kości w szkielecie nie ma: nazwy się nie udały
            mapa, uwagi = (nazwij_ptak_pary(arm, mn, mx, zmien=zmien) if args.typ == "ptak" else
                           nazwij_stawonog_pary(arm, mn, mx, 3 if args.typ == "owad" else 4, zmien=zmien))
            if uwagi:
                raise ValueError(uwagi[0])
            return mapa, uwagi
    else:
        nazwij_typ = lambda zmien=True: nazwij_zwierze(arm, z0, z1 - z0, zmien=zmien)          # noqa: E731
    try:
        raport["mapowanie_kosci"], uwagi_przed = nazwij_typ()
        raport["nazwy"] = {"zwierze": "czworonóg", "ptak": "ptak", "owad": "owad", "pajak": "pająk", "ryba": "ryba"}[args.typ]
        raport["naprawy"] = napraw_zwierze(arm, z0, z1 - z0, kopyta=args.typ == "zwierze")
        _, raport["uwagi"] = nazwij_typ(zmien=False)   # kontrola po naprawie
        raport["uwagi_przed_naprawa"] = uwagi_przed
    except ValueError as e:
        raport["mapowanie_kosci"], raport["uwagi"] = {}, []
        raport["nazwy"] = f"nie udało się: {e}"
else:
    raport["mapowanie_kosci"] = {}
    raport["nazwy"] = "SkinTokens (bone_N)"
# ---------- kość Root (Unreal): tylko gdy nazwy się udały – inaczej model i tak wraca do UI z błędem ----------
raport["root_dodany"] = False
if args.typ != "inny" and raport["mapowanie_kosci"]:
    raport["root_dodany"] = dodaj_root(arm)
    raport["kosci"] = len(arm.data.bones)
    raport["korzen"] = next(b.name for b in arm.data.bones if b.parent is None)
wierzch = bez_wag = maks = 0
for m in siatki:
    for v in m.data.vertices:
        w = sum(1 for g in v.groups if g.weight > 0)
        wierzch += 1
        bez_wag += w == 0
        maks = max(maks, w)
raport.update(wierzcholki=wierzch, bez_wag=bez_wag, max_wplywow=maks)

# ---------- zapis (przed pozą testową) ----------
for o in bpy.data.objects:
    o.select_set(o is arm or o in siatki)
pliki = {}
if "glb" in args.format:
    bpy.ops.export_scene.gltf(filepath=str(cel / f"{args.id}.glb"), export_format="GLB", use_selection=True)
    pliki["glb"] = f"{args.id}.glb"
if "fbx" in args.format:
    bpy.ops.export_scene.fbx(filepath=str(cel / f"{args.id}.fbx"), use_selection=True, apply_unit_scale=True,
                             apply_scale_options="FBX_SCALE_UNITS", path_mode="COPY", embed_textures=True,
                             axis_forward="-Y", axis_up="Z", add_leaf_bones=False)
    pliki["fbx"] = f"{args.id}.fbx"
raport["pliki"] = {k: {"plik": v, "mb": round((cel / v).stat().st_size / 1e6, 1)} for k, v in pliki.items()}

# ---------- poza testowa: spoczynek vs wygięte gałęzie (Cycles CPU) ----------
sc = bpy.context.scene
sc.render.engine = "CYCLES"
sc.cycles.device = "CPU"
sc.cycles.samples = 16
sc.cycles.use_denoising = True
sc.render.resolution_x = sc.render.resolution_y = 400
sc.world = bpy.data.worlds.new("tlo")
sc.world.use_nodes = True
sc.world.node_tree.nodes["Background"].inputs[0].default_value = (0.75, 0.75, 0.75, 1)
slonce = bpy.data.objects.new("slonce", bpy.data.lights.new("slonce", "SUN"))
slonce.data.energy = 3
slonce.rotation_euler = (0.9, 0, 0.5)
sc.collection.objects.link(slonce)
kam = bpy.data.objects.new("kamera", bpy.data.cameras.new("kamera"))
sc.collection.objects.link(kam)
sc.camera = kam
kam.data.type = "ORTHO"
pts = [m.matrix_world @ mathutils.Vector(c) for m in siatki for c in m.bound_box]
mn = mathutils.Vector([min(p[i] for p in pts) for i in range(3)])
mx = mathutils.Vector([max(p[i] for p in pts) for i in range(3)])
srodek, rozmiar = (mn + mx) / 2, max(mx - mn)
kam.data.ortho_scale = rozmiar * 1.25
klatki = []


def zdjecie(nazwa, kierunek):
    kam.location = srodek + mathutils.Vector(kierunek).normalized() * rozmiar * 3
    kam.rotation_euler = (srodek - kam.location).to_track_quat("-Z", "Y").to_euler()
    p = str(cel / f"_{nazwa}.png")
    sc.render.filepath = p
    bpy.ops.render.render(write_still=True)
    klatki.append(p)


zdjecie("spoczynek_przod", (0, -1, 0.15))
zdjecie("spoczynek_bok", (1, 0, 0.15))
poczatki = [c for b in arm.data.bones if len(b.children) > 1 for c in b.children]
for kb in poczatki:
    pb = arm.pose.bones[kb.name]
    pb.rotation_mode = "XYZ"
    pb.rotation_euler = (math.radians(35), 0, 0)
bpy.context.view_layer.update()
zdjecie("poza_przod", (0, -1, 0.15))
zdjecie("poza_bok", (1, 0, 0.15))
W = 400
plotno = bpy.data.images.new("poza", W * 4, W)
px = [0.0] * (W * 4 * W * 4)
for i, p in enumerate(klatki):
    im = bpy.data.images.load(p)
    q = list(im.pixels)
    for y in range(W):
        s = (y * W * 4 + i * W) * 4
        px[s:s + W * 4] = q[y * W * 4:(y + 1) * W * 4]
    bpy.data.images.remove(im)
    os.remove(p)
plotno.pixels = px
plotno.filepath_raw = str(cel / "poza.png")
plotno.file_format = "PNG"
plotno.save()
raport["galezi_w_pozie"] = len(poczatki)
(cel / "raport.json").write_text(json.dumps(raport, indent=2, ensure_ascii=False))
print("@@ " + json.dumps(raport, ensure_ascii=False))
