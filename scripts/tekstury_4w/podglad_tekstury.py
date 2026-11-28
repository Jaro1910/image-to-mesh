# Podgląd bryły z teksturą POD KĄTEM (autor 1.11: rzut z przodu zawsze wygląda dobrze): przód 3/4 z góry | tył 3/4 z góry |
# bok z góry | twarz 3/4 | twarz z profilu skośnie; Workbench bez światła (kolor = tekstura).
#     blender -b --factory-startup --python podglad_tekstury.py -- <tekstura.glb> <wyjscie.png> <ID>
import math
import sys

import bpy
from mathutils import Vector

glb, wy, ID = sys.argv[sys.argv.index("--") + 1:][:3]
bpy.ops.wm.read_factory_settings(use_empty=True); bpy.ops.import_scene.gltf(filepath=glb); bpy.context.view_layer.update()
ms = [o for o in bpy.data.objects if o.type == "MESH" and (o.parent or any(m.type == "ARMATURE" for m in o.modifiers) or len(o.data.vertices) > 1000)]
pk = [o.matrix_world @ v.co for o in ms for v in o.data.vertices]
mn = Vector([min(p[k] for p in pk) for k in range(3)]); mx = Vector([max(p[k] for p in pk) for k in range(3)]); c = (mn + mx) / 2; h = mx.z - mn.z
sc = bpy.context.scene; sc.render.engine = "BLENDER_WORKBENCH"; sc.display.shading.light = "FLAT"; sc.display.shading.color_type = "TEXTURE"
sc.render.resolution_x = 700; sc.render.resolution_y = 1400; sc.render.film_transparent = False; sc.world = bpy.data.worlds.new("W"); sc.world.color = (0.35, 0.35, 0.35)
glowa = Vector((c.x, c.y, mx.z - 0.09 * h))
widoki = [("przod_skos", c, (-0.7, -0.7, 0.4), h * 1.1), ("tyl_skos", c, (0.7, 0.7, 0.4), h * 1.1), ("bok_z_gory", c, (1.0, -0.25, 0.7), h * 1.1),
          ("twarz_skos", glowa, (-0.6, -0.75, 0.3), h * 0.22), ("twarz_profil", glowa, (0.9, -0.4, 0.15), h * 0.22)]   # (nazwa, cel, kierunek od celu do kamery, kadr)
pliki = []
for n, cel, kier, skala in widoki:
    cam = bpy.data.objects.new("C" + n, bpy.data.cameras.new("C" + n)); sc.collection.objects.link(cam); sc.camera = cam
    kier = Vector(kier).normalized(); cam.data.type = "ORTHO"; cam.data.ortho_scale = skala; cam.location = cel + kier * 6
    cam.rotation_euler = kier.to_track_quat("Z", "Y").to_euler()
    if n.startswith("twarz"):
        sc.render.resolution_x = 700; sc.render.resolution_y = 700
    sc.render.filepath = wy.replace(".png", f"_{n}.png"); bpy.ops.render.render(write_still=True); pliki.append(sc.render.filepath)
try:
    from PIL import Image, ImageDraw, ImageFont
    ims = [Image.open(p).convert("RGB") for p in pliki]
    hh = 700; ims = [im.resize((int(im.size[0] * hh / im.size[1]), hh)) for im in ims]
    out = Image.new("RGB", (sum(im.size[0] for im in ims), hh + 34), "white"); d = ImageDraw.Draw(out); x = 0
    try: f = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 20)
    except Exception: f = None
    for im, (n, *_) in zip(ims, widoki):
        out.paste(im, (x, 34)); d.text((x + 6, 6), f"{ID} {n}", fill="black", font=f); x += im.size[0]
    out.save(wy)
except Exception as e:
    print("PIL:", e)
print("@@ podglad", wy)
