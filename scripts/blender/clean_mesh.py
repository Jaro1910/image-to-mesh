"""Etap `clean`: surowy model -> model gotowy do silnika (karta 3 UI). Bez karty graficznej.

Uruchamianie (Blender bez okna):
    blender --background --factory-startup --python clean_mesh.py -- \
        --wejscie model.glb|.gltf|.fbx|.obj --wyjscie <katalog> --id <id> (--wysokosc 2.0 | --wymiar z:2.0) \
        [--origin podstawa_srodek] [--tris 0] [--tex 2048] [--format glb fbx] [--jednostronny|--dwustronny] \
        [--glowa mesh_glowa.glb --glowa_udzial 0.18]

Wynik w <katalog>/:
    <id>.glb / <id>.fbx    model
    podglad.png            przód / bok / tył / góra (Cycles na procesorze, z przezroczystością)
    raport.json            wymiary, trójkąty, tekstury, maska alfa, dwustronność, ustawienia

Co robi:
- łączy wszystkie siatki w jedną, skala jednolita wg `--wymiar`:
    z:2.2 / x:4.0 / y:1.5    podany bok ma podaną długość w metrach (`--wysokosc H` = skrót dla `z:H`),
    bbox:2.0x2.0x0.1         obiekt mieści się w pudełku X×Y×Z – skala po osi, która ogranicza najmocniej,
- origin wg `--origin` i obiekt w (0,0,0):
    podstawa_srodek (domyślnie: środek X/Y, najniższy Z – stoi na ziemi), podstawa_rog (min X, min Y, min Z – moduły
    budowlane, snapping w Unrealu), krawedz_x (min X, środek Y, min Z – oś zawiasu pionowego na krawędzi X),
    krawedz_y (środek X, min Y, min Z), srodek (środek bryły), punkt:X,Y,Z (metry, względem rogu min X/min Y/min Z),
- `--tris N` > 0: decymacja do N trójkątów; 0 = bez decymacji,
- `--tex N`: tekstury większe niż N px zmniejszane do N,
- maska alfa: kanał alfa tekstury koloru podłączony jako maska – tylko gdy tekstura ma przezroczyste miejsca
  (TRELLIS zapisuje tam kształt drobnych liści, ale sam go nie podłącza),
- materiał dwustronny (cienkie liście i płatki), chyba że `--jednostronny` (`--dwustronny` – jawnie),
- matowo: połysk najwyżej `--polysk` (domyślnie 0.05 – szorstkość >= 0,95, metaliczność <= 0,05; matowy.py),
- `--glowa`: postać ludzka – głowa podmieniona na dokładniejszą z osobnego przebiegu TRELLIS (podmiana_glowy.py).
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

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
parser = argparse.ArgumentParser()
parser.add_argument("--wejscie", required=True)
parser.add_argument("--wyjscie", required=True)
parser.add_argument("--id", required=True)
parser.add_argument("--wysokosc", type=float, help="docelowa wysokość obiektu w metrach (skrót dla --wymiar z:H)")
parser.add_argument("--wymiar", help="z:2.2 | x:4.0 | y:1.5 | bbox:2.0x2.0x0.1 – wymiar docelowy w metrach")
parser.add_argument("--origin", default="podstawa_srodek",
                    help="podstawa_srodek | podstawa_rog | krawedz_x | krawedz_y | srodek | punkt:X,Y,Z")
parser.add_argument("--tris", type=int, default=0, help="docelowa liczba trójkątów; 0 = bez decymacji")
parser.add_argument("--tex", type=int, default=2048, help="maksymalny bok tekstury w px")
parser.add_argument("--format", nargs="+", choices=["glb", "fbx"], default=["glb", "fbx"])
strony = parser.add_mutually_exclusive_group()
strony.add_argument("--jednostronny", action="store_true")
strony.add_argument("--dwustronny", action="store_true", help="domyślnie; podane jawnie, gdy preset mówi inaczej")
parser.add_argument("--polysk", type=float, default=0.05, help="maks. połysk: szorstkość >= 1-p, metaliczność <= p")
parser.add_argument("--glowa", help="siatka głowy z osobnego przebiegu TRELLIS (mesh_glowa.glb)")
parser.add_argument("--glowa_udzial", type=float, default=0.18, help="część wysokości postaci w kadrze głowy")
args = parser.parse_args(argv)
if not args.wymiar and args.wysokosc is None:
    parser.error("podaj --wymiar albo --wysokosc")
wymiar = args.wymiar or f"z:{args.wysokosc:g}"


def czytaj_wymiar(tekst: str) -> tuple[str, list[float]]:
    """'z:2.2' -> ('z', [2.2]); 'bbox:2x2x0.1' -> ('bbox', [2.0, 2.0, 0.1]). Błąd formatu kończy skrypt."""
    try:
        os_, wart = tekst.lower().split(":", 1)
        liczby = [float(v) for v in wart.split("x")]
    except ValueError:
        sys.exit(f"zły --wymiar: {tekst!r} (oczekiwane z:2.2, x:4.0, y:1.5 albo bbox:2.0x2.0x0.1)")
    if os_ in ("x", "y", "z") and len(liczby) == 1 and liczby[0] > 0:
        return os_, liczby
    if os_ == "bbox" and len(liczby) == 3 and all(v > 0 for v in liczby):
        return os_, liczby
    sys.exit(f"zły --wymiar: {tekst!r} (oczekiwane z:2.2, x:4.0, y:1.5 albo bbox:2.0x2.0x0.1)")


def punkt_origin(tekst: str, mn, mx):
    """Punkt (w układzie obiektu), który ma trafić do (0,0,0). mn/mx – rogi pudełka obiektu."""
    sr = (mn + mx) / 2
    if tekst == "podstawa_srodek":
        return mathutils.Vector((sr.x, sr.y, mn.z))
    if tekst == "podstawa_rog":
        return mathutils.Vector((mn.x, mn.y, mn.z))
    if tekst == "krawedz_x":
        return mathutils.Vector((mn.x, sr.y, mn.z))
    if tekst == "krawedz_y":
        return mathutils.Vector((sr.x, mn.y, mn.z))
    if tekst == "srodek":
        return sr
    if tekst.startswith("punkt:"):
        try:
            x, y, z = (float(v) for v in tekst[6:].split(","))
        except ValueError:
            sys.exit(f"zły --origin: {tekst!r} (oczekiwane punkt:X,Y,Z w metrach od rogu min)")
        return mn + mathutils.Vector((x, y, z))
    sys.exit(f"zły --origin: {tekst!r} (podstawa_srodek | podstawa_rog | krawedz_x | krawedz_y | srodek | punkt:X,Y,Z)")


os_wymiaru, metry = czytaj_wymiar(wymiar)
wejscie, cel = Path(args.wejscie), Path(args.wyjscie)
cel.mkdir(parents=True, exist_ok=True)
start = time.monotonic()


def trojkaty(obj):
    return sum(len(p.vertices) - 2 for p in obj.data.polygons)


# ---------- import ----------
bpy.ops.wm.read_factory_settings(use_empty=True)
roz = wejscie.suffix.lower()
if roz in (".glb", ".gltf"):
    bpy.ops.import_scene.gltf(filepath=str(wejscie))
elif roz == ".fbx":
    bpy.ops.import_scene.fbx(filepath=str(wejscie))
elif roz == ".obj":
    bpy.ops.wm.obj_import(filepath=str(wejscie))
else:
    sys.exit(f"nieobsługiwany format: {roz}")
siatki = [o for o in bpy.data.objects if o.type == "MESH"]
if not siatki:
    sys.exit("w pliku nie ma żadnej siatki")
bpy.ops.object.select_all(action="DESELECT")
for o in siatki:                                   # odpinamy od rodziców z zachowaniem położenia
    m = o.matrix_world.copy()
    o.parent = None
    o.matrix_world = m
    o.select_set(True)
bpy.context.view_layer.objects.active = siatki[0]
if len(siatki) > 1:
    bpy.ops.object.join()
obj = bpy.context.view_layer.objects.active
obj.name = args.id
for o in list(bpy.data.objects):                  # puste węzły, kości, kamery z importu
    if o is not obj:
        bpy.data.objects.remove(o, do_unlink=True)
obj.modifiers.clear()
obj.select_set(True)
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
raport = {"id": args.id, "zrodlo": str(wejscie), "siatek_w_pliku": len(siatki), "trojkaty_przed": trojkaty(obj)}

# ---------- skala i origin ----------
d0 = obj.dimensions
if min(d0) <= 0:
    sys.exit(f"obiekt ma zerowy wymiar: {[round(v, 4) for v in d0]}")
if os_wymiaru == "bbox":
    stosunki = {o: metry[i] / d0[i] for i, o in enumerate("xyz")}
    os_ogr = min(stosunki, key=stosunki.get)             # oś, która ogranicza najmocniej – obiekt mieści się w pudełku
    s = stosunki[os_ogr]
    raport["wymiar_os_ograniczajaca"] = os_ogr
else:
    s = metry[0] / d0["xyz".index(os_wymiaru)]
obj.scale = (s, s, s)
bpy.ops.object.transform_apply(scale=True)
xs, ys, zs = zip(*((v.co.x, v.co.y, v.co.z) for v in obj.data.vertices))
mn, mx = mathutils.Vector((min(xs), min(ys), min(zs))), mathutils.Vector((max(xs), max(ys), max(zs)))
origin = punkt_origin(args.origin, mn, mx)
obj.data.transform(mathutils.Matrix.Translation(-origin))
obj.location = (0, 0, 0)
raport["wymiar"] = wymiar
raport["origin"] = args.origin
raport["origin_od_rogu_m"] = [round(v, 3) for v in (origin - mn)]   # gdzie w bryle leży (0,0,0), od rogu min
rozmiar = max(obj.dimensions)

# ---------- sklejenie siatki i spójne normalne ----------
# Import GLB rozcina wierzchołki na szwach UV (dziesiątki tysięcy osobnych kawałków). Bez sklejenia decymacja upraszcza
# każdy kawałek osobno: rwie siatkę (dziury) i odwraca ściany. UV są zapisane w narożnikach ścian, więc zostają.
bm = bmesh.new()
bm.from_mesh(obj.data)
przed_skl = len(bm.verts)
bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6 * rozmiar)
bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
raport["sklejone_wierzcholki"] = przed_skl - len(bm.verts)
bm.to_mesh(obj.data)
bm.free()
obj.data.update()

# ---------- podmiana głowy (postać ludzka) ----------
if args.glowa:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from podmiana_glowy import podmien  # noqa: E402
    try:
        raport["glowa"] = podmien(obj, args.glowa, args.glowa_udzial)
    except ValueError as e:
        raport["glowa"] = {"blad": str(e)}

# ---------- decymacja ----------
if args.tris > 0 and trojkaty(obj) > args.tris:
    mod = obj.modifiers.new("decymacja", "DECIMATE")
    mod.ratio = args.tris / trojkaty(obj)
    mod.delimit = {"UV"}                          # szwy tekstury zostają na miejscu (bez rozjeżdżania tekstury)
    bpy.ops.object.modifier_apply(modifier=mod.name)
raport["trojkaty_po"] = trojkaty(obj)
raport["wymiary_m"] = [round(v, 3) for v in obj.dimensions]

# ---------- tekstury ----------
tekstury = []
for img in bpy.data.images:
    if img.size[0] == 0:
        continue
    przed = tuple(img.size)
    if max(przed) > args.tex:
        k = args.tex / max(przed)
        img.scale(int(przed[0] * k), int(przed[1] * k))
    tekstury.append({"nazwa": img.name, "przed": przed, "po": tuple(img.size)})
raport["tekstury"] = tekstury

# ---------- materiały: maska alfa i dwustronność ----------
maski = []
for mat in obj.data.materials:
    if mat is None or not mat.use_nodes:
        continue
    mat.use_backface_culling = args.jednostronny
    nt = mat.node_tree
    bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if bsdf is None or bsdf.inputs["Alpha"].is_linked or not bsdf.inputs["Base Color"].is_linked:
        continue
    zrodlo = bsdf.inputs["Base Color"].links[0].from_node
    if zrodlo.type != "TEX_IMAGE" or zrodlo.image is None:
        continue
    px = zrodlo.image.pixels[:]
    przezroczyste = sum(1 for a in px[3::4] if a < 0.5) / max(1, len(px) // 4)
    if przezroczyste < 0.001:                     # tekstura bez dziur – materiał zostaje nieprzezroczysty
        continue
    prog = nt.nodes.new("ShaderNodeMath")
    prog.operation = "ROUND"                      # próg 0,5 – eksporter glTF zapisuje to jako alphaMode MASK
    nt.links.new(zrodlo.outputs["Alpha"], prog.inputs[0])
    nt.links.new(prog.outputs[0], bsdf.inputs["Alpha"])
    maski.append({"material": mat.name, "przezroczyste_px_%": round(przezroczyste * 100, 1)})
raport["maska_alfa"] = maski
raport["dwustronny"] = not args.jednostronny
sys.path.insert(0, str(Path(__file__).resolve().parent))
from matowy import zmatow  # noqa: E402
raport["matowosc"] = {"polysk_max": args.polysk, "materialy": zmatow(args.polysk)}

# ---------- eksport ----------
pliki = {}
if "glb" in args.format:
    p = cel / f"{args.id}.glb"
    bpy.ops.export_scene.gltf(filepath=str(p), export_format="GLB", use_selection=True)
    pliki["glb"] = p.name
if "fbx" in args.format:
    p = cel / f"{args.id}.fbx"
    bpy.ops.export_scene.fbx(filepath=str(p), use_selection=True, apply_unit_scale=True,
                             apply_scale_options="FBX_SCALE_UNITS", path_mode="COPY", embed_textures=True,
                             axis_forward="-Y", axis_up="Z")
    pliki["fbx"] = p.name
raport["pliki"] = {k: {"plik": v, "mb": round((cel / v).stat().st_size / 1e6, 1)} for k, v in pliki.items()}

# ---------- podgląd z 4 stron: Cycles na procesorze (bez karty graficznej), z przezroczystością ----------
sc = bpy.context.scene
sc.render.engine = "CYCLES"
sc.cycles.device = "CPU"
sc.cycles.samples = 24
sc.cycles.use_denoising = True
sc.render.resolution_x = sc.render.resolution_y = 512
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
d = obj.dimensions
kam.data.ortho_scale = max(d) * 1.15
srodek = mathutils.Vector((0, 0, d.z / 2))
klatki = []
for nazwa, kier in (("przod", (0, -1, 0)), ("bok", (1, 0, 0)), ("tyl", (0, 1, 0)), ("gora", (0, 0, 1))):
    kam.location = srodek + mathutils.Vector(kier) * max(d) * 3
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
        start_px = (y * W * 4 + i * W) * 4
        piksele[start_px:start_px + W * 4] = px[y * W * 4:(y + 1) * W * 4]
    bpy.data.images.remove(im)
    os.remove(sciezka)
plotno.pixels = piksele
plotno.filepath_raw = str(cel / "podglad.png")
plotno.file_format = "PNG"
plotno.save()

raport["ustawienia"] = {"wysokosc_m": args.wysokosc, "wymiar": wymiar, "origin": args.origin, "tris": args.tris,
                        "tex": args.tex, "format": args.format, "dwustronny": not args.jednostronny,
                        "polysk": args.polysk}
raport["czas_s"] = round(time.monotonic() - start, 1)
(cel / "raport.json").write_text(json.dumps(raport, indent=2, ensure_ascii=False))
print("@@ " + json.dumps(raport, ensure_ascii=False))
