"""Etap `eksport` (karta 6 UI): zaakceptowany model (03_clean – statyczny, 04_szkielet – ze szkieletem) -> paczka pod
Unreal Engine 5. Bez karty graficznej.

    blender --background --factory-startup --python eksport_unreal.py -- \
        --wejscie model.glb --wyjscie <katalog> --id <ID z manifestu> [--szkielet brak|czlowiek|zwierze|ptak|ryba]

Wynik w <katalog>/ (nazwy z configs/eksport.json):
    SM_<ID>.fbx / SK_<ID>.fbx   siatka (+ szkielet); 1 jednostka = 1 cm (apply_unit_scale + FBX_SCALE_UNITS), osie wg
                                UNREAL_OSIE, bez leaf bones, bez kamer i świateł, tekstury nieosadzone
    T_<ID>_BC.png               kolor + alfa (sRGB)
    T_<ID>_N.png                normalne – tylko gdy materiał je ma
    T_<ID>_ORM.png              R = okluzja (1.0), G = szorstkość, B = metaliczność (spakowane tutaj)
    raport.json                 + „@@ {json}” na stdout
Materiały z karty 5 (po częściach): T_<ID>_glowa_BC, T_<ID>_tulow_BC…; inne kolejne materiały: T_<ID>_2_BC itd.
Szkielet: obiekt armatury nazywa się „Armature” –
importer Unreala nie robi z niego dodatkowej kości, korzeniem zostaje Root (z karty 4).
"""
import argparse
import json
import sys
import time
from pathlib import Path

import bpy
import mathutils
import numpy as np

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
parser = argparse.ArgumentParser()
parser.add_argument("--wejscie", required=True)
parser.add_argument("--wyjscie", required=True)
parser.add_argument("--id", required=True, help="id z manifestu bez zmian, np. MB-01, NPC-GL-01, G-R-0148")
parser.add_argument("--szkielet", default="brak", choices=["brak", "czlowiek", "zwierze", "ptak", "ryba"])
args = parser.parse_args(argv)

KONFIG = json.loads((Path(__file__).resolve().parent.parent.parent / "configs/eksport.json").read_text())
NAZWY, OSIE = KONFIG["nazwy"], KONFIG["UNREAL_OSIE"]
cel = Path(args.wyjscie)
cel.mkdir(parents=True, exist_ok=True)
start = time.monotonic()
ident = args.id

# ---------- import ----------
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=args.wejscie)
arm = next((o for o in bpy.data.objects if o.type == "ARMATURE"), None)
if arm is not None:
    siatki = [o for o in bpy.data.objects if o.type == "MESH" and any(m.type == "ARMATURE" for m in o.modifiers)]
else:
    siatki = [o for o in bpy.data.objects if o.type == "MESH"]
if not siatki:
    sys.exit("w pliku nie ma żadnej siatki")
for o in list(bpy.data.objects):                 # kulki-wskaźniki, puste węzły, kamery, światła z importu
    if o is not arm and o not in siatki:
        bpy.data.objects.remove(o, do_unlink=True)
ze_szkieletem = arm is not None
nazwa = (NAZWY["siatka_szkieletowa"] if ze_szkieletem else NAZWY["siatka_statyczna"]).format(id=ident)
for i, o in enumerate(siatki):
    o.name = nazwa if i == 0 else f"{nazwa}_{i + 1}"
if arm is not None:
    arm.name = "Armature"
    arm.data.name = "Armature"
raport = {"id": ident, "zrodlo": args.wejscie, "szkielet": args.szkielet if ze_szkieletem else "brak",
          "siatek": len(siatki), "osie": {**OSIE}}


# ---------- tekstury: BC (kolor + alfa), N (normalne), ORM (R = 1, G = szorstkość, B = metaliczność) ----------
def zrodlo(gniazdo, glebokosc=0):
    """Obraz zasilający gniazdo BSDF: (obraz, kanał) – kanał 'R'/'G'/'B'/'A' dla wartości skalarnej, None dla koloru."""
    if not gniazdo.is_linked or glebokosc > 6:
        return None, None
    link = gniazdo.links[0]
    n, s = link.from_node, link.from_socket.name
    if n.type == "TEX_IMAGE":
        return n.image, ("A" if s == "Alpha" else None)
    if n.type == "SEPARATE_COLOR":
        img, _ = zrodlo(n.inputs[0], glebokosc + 1)
        return img, {"Red": "R", "Green": "G", "Blue": "B"}.get(s)
    if n.type == "NORMAL_MAP":
        return zrodlo(n.inputs["Color"], glebokosc + 1)
    for we in n.inputs:                               # MATH (próg alfa), MIX itp. – pierwsze podłączone wejście
        if we.is_linked:
            return zrodlo(we, glebokosc + 1)
    return None, None


def piksele(img):
    px = np.empty(img.size[0] * img.size[1] * 4, dtype=np.float32)
    img.pixels.foreach_get(px)
    return px.reshape(img.size[1], img.size[0], 4)


def zapisz_png(px, sciezka: Path, kolor: bool):
    h, w = px.shape[:2]
    im = bpy.data.images.new(sciezka.stem, w, h, alpha=True, float_buffer=False)
    im.colorspace_settings.name = "sRGB" if kolor else "Non-Color"
    im.alpha_mode = "CHANNEL_PACKED"
    im.pixels.foreach_set(np.ascontiguousarray(px, dtype=np.float32).ravel())
    im.filepath_raw = str(sciezka)
    im.file_format = "PNG"
    im.save()
    bpy.data.images.remove(im)
    return {"plik": sciezka.name, "px": [w, h]}


def kanal(img, k, domyslna: float, rozmiar):
    """Kanał obrazu jako macierz h×w (albo stała, gdy obrazu nie ma)."""
    if img is None or img.size[0] == 0:
        return np.full(rozmiar, domyslna, dtype=np.float32)
    px = piksele(img)
    if px.shape[:2] != tuple(rozmiar):                # różne rozmiary tekstur w jednym materiale – nie spotykane, ale bez wywrotki
        return np.full(rozmiar, float(px[..., "RGBA".index(k or "R")].mean()), dtype=np.float32)
    return px[..., "RGBA".index(k or "R")]


materialy = {}
for o in siatki:
    for m in o.data.materials:
        if m is not None and m.name not in materialy:
            materialy[m.name] = m
tekstury = []
for k, (stara, mat) in enumerate(materialy.items(), 1):
    # materiał z karty 5 nazywa się M_<id_pipeline>__<czesc> -> sufiks _<czesc> (T_<ID>_glowa_BC, T_<ID>_reka_L_BC); inaczej _2, _3…
    czesc = stara.split("__", 1)[1] if stara.startswith("M_") and "__" in stara else ""
    sufiks = f"_{czesc}" if czesc and czesc != "caly" else ("" if k == 1 else f"_{k}")
    wpis = {"material": NAZWY["material"].format(id=ident) + sufiks, "material_zrodlowy": stara, "czesc": czesc or None}
    bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None) if mat.use_nodes else None
    if bsdf is None:
        wpis["uwaga"] = "materiał bez Principled BSDF – bez tekstur"
        tekstury.append(wpis)
        mat.name = wpis["material"]
        continue
    bc, _ = zrodlo(bsdf.inputs["Base Color"])
    alfa, alfa_k = zrodlo(bsdf.inputs["Alpha"])
    nrm, _ = zrodlo(bsdf.inputs["Normal"])
    rough, rough_k = zrodlo(bsdf.inputs["Roughness"])
    metal, metal_k = zrodlo(bsdf.inputs["Metallic"])
    if bc is not None and bc.size[0] > 0:
        px = piksele(bc)
        if alfa is not None and alfa is not bc and alfa.size[0] > 0 and alfa.size[:2] == bc.size[:2]:
            px = px.copy()
            px[..., 3] = piksele(alfa)[..., "RGBA".index(alfa_k or "A")]
        elif not bsdf.inputs["Alpha"].is_linked:
            px = px.copy()
            px[..., 3] = 1.0                                  # alfa z pliku nieużywana w materiale – nie przenosimy dziur
        wpis["BC"] = zapisz_png(px, cel / (NAZWY["tekstura_kolor"].format(id=ident + sufiks) + ".png"), kolor=True)
        rozmiar = px.shape[:2]
    else:
        kol = bsdf.inputs["Base Color"].default_value
        px = np.empty((4, 4, 4), dtype=np.float32)
        px[...] = (kol[0], kol[1], kol[2], 1.0)
        wpis["BC"] = {**zapisz_png(px, cel / (NAZWY["tekstura_kolor"].format(id=ident + sufiks) + ".png"), kolor=True),
                      "uwaga": "stały kolor materiału (bez tekstury)"}
        rozmiar = (4, 4)
    if nrm is not None and nrm.size[0] > 0:
        px = piksele(nrm).copy()
        px[..., 3] = 1.0
        wpis["N"] = zapisz_png(px, cel / (NAZWY["tekstura_normalne"].format(id=ident + sufiks) + ".png"), kolor=False)
    r_tex = rough is not None and rough.size[0] > 0
    m_tex = metal is not None and metal.size[0] > 0
    if r_tex or m_tex:
        rozmiar = tuple((rough if r_tex else metal).size[::-1])
    orm = np.empty((*rozmiar, 4), dtype=np.float32)
    orm[..., 0] = 1.0
    orm[..., 1] = kanal(rough if r_tex else None, rough_k, float(bsdf.inputs["Roughness"].default_value), rozmiar)
    orm[..., 2] = kanal(metal if m_tex else None, metal_k, float(bsdf.inputs["Metallic"].default_value), rozmiar)
    orm[..., 3] = 1.0
    wpis["ORM"] = {**zapisz_png(orm, cel / (NAZWY["tekstura_orm"].format(id=ident + sufiks) + ".png"), kolor=False),
                   "szorstkosc": "tekstura" if r_tex else round(float(bsdf.inputs["Roughness"].default_value), 3),
                   "metalicznosc": "tekstura" if m_tex else round(float(bsdf.inputs["Metallic"].default_value), 3)}
    mat.name = wpis["material"]
    tekstury.append(wpis)
raport["materialy"] = tekstury
raport["tekstury"] = [w[t]["plik"] for w in tekstury for t in ("BC", "N", "ORM") if t in w]

# ---------- geometria do raportu ----------
pts = [m.matrix_world @ mathutils.Vector(c) for m in siatki for c in m.bound_box]
mn = [min(p[i] for p in pts) for i in range(3)]
mx = [max(p[i] for p in pts) for i in range(3)]
raport["wymiary_m"] = [round(mx[i] - mn[i], 3) for i in range(3)]
raport["min_m"] = [round(v, 3) for v in mn]
raport["trojkaty"] = sum(len(p.vertices) - 2 for m in siatki for p in m.data.polygons)
if arm is not None:
    raport["kosci"] = len(arm.data.bones)
    raport["korzen"] = next(b.name for b in arm.data.bones if b.parent is None)

# ---------- FBX ----------
for o in bpy.data.objects:
    o.select_set(o is arm or o in siatki)
bpy.context.view_layer.objects.active = siatki[0]
plik = cel / f"{nazwa}.fbx"
bpy.ops.export_scene.fbx(filepath=str(plik), use_selection=True, object_types={"MESH", "ARMATURE"},
                         apply_unit_scale=True, apply_scale_options="FBX_SCALE_UNITS",
                         axis_forward=OSIE["axis_forward"], axis_up=OSIE["axis_up"],
                         add_leaf_bones=False, use_armature_deform_only=False, bake_anim=False,
                         mesh_smooth_type="FACE", use_mesh_modifiers=True, path_mode="STRIP", embed_textures=False)
raport["plik_fbx"] = plik.name
raport["fbx_mb"] = round(plik.stat().st_size / 1e6, 2)
raport["czas_s"] = round(time.monotonic() - start, 1)
(cel / "raport.json").write_text(json.dumps(raport, indent=2, ensure_ascii=False))
print("@@ " + json.dumps(raport, ensure_ascii=False))
