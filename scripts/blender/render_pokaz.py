"""Rendery do dokumentacji / README (28.11.2026): model (GLB/FBX) z teksturą – ujęcia statyczne albo klatki animacji.

    blender -b --factory-startup --python render_pokaz.py -- --model <plik.glb> --wyjscie <katalog> --nazwa <prefiks>
        [--ujecia przod,tyl,34]  [--ruch --klatki 48]  [--px 640]

Statyczne: <prefiks>_<ujęcie>.png (przód = widok na -Y, tył, 34 = trzy czwarte). Ruch: pierwsza akcja z pliku, kamera 3/4,
<prefiks>_ruch_0001.png … (klatki równomiernie z całej akcji). Tło przezroczyste, Eevee, światło studyjne; kamera ortogonalna
dopasowana do bryły (przy ruchu – do zasięgu ruchu w całej akcji).
"""
import argparse
import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

a = argparse.ArgumentParser()
a.add_argument("--model", required=True); a.add_argument("--wyjscie", required=True); a.add_argument("--nazwa", required=True)
a.add_argument("--ujecia", default="przod,tyl,34"); a.add_argument("--ruch", action="store_true"); a.add_argument("--klatki", type=int, default=48)
a.add_argument("--co", type=int, default=0, help="ruch: co która klatka akcji (np. 2); 0 = --klatki równomiernie")
a.add_argument("--px", type=int, default=640)
a.add_argument("--popiersie", type=float, default=0.0, help="zbliżenie od tej wysokości (ułamek wzrostu, np. 0.62 = od piersi) w górę")
A = a.parse_args(sys.argv[sys.argv.index("--") + 1:])
W = Path(A.wyjscie); W.mkdir(parents=True, exist_ok=True)

bpy.ops.wm.read_factory_settings(use_empty=True)
if A.model.lower().endswith(".fbx"):
    bpy.ops.import_scene.fbx(filepath=A.model)
else:
    bpy.ops.import_scene.gltf(filepath=A.model)
sc = bpy.context.scene
siatki = [o for o in sc.objects if o.type == "MESH"]
for o in list(sc.objects):                 # kształty kości z importu GLB
    if o.type == "MESH" and o.parent is None and not o.data.materials and any(x.type == "ARMATURE" for x in sc.objects):
        if len(o.data.vertices) < 200:
            bpy.data.objects.remove(o, do_unlink=True)
siatki = [o for o in sc.objects if o.type == "MESH"]
arm = next((o for o in sc.objects if o.type == "ARMATURE"), None)

for silnik in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE", "BLENDER_WORKBENCH"):
    try:
        sc.render.engine = silnik; break
    except TypeError:
        continue
sc.render.film_transparent = True; sc.render.resolution_x = sc.render.resolution_y = A.px
sc.render.image_settings.file_format = "PNG"; sc.render.image_settings.color_mode = "RGBA"
try:
    sc.view_settings.view_transform = "Standard"
except TypeError:
    pass
sw = bpy.data.worlds.new("swiat"); sc.world = sw; sw.use_nodes = True
tlo = next(n for n in sw.node_tree.nodes if n.type == "BACKGROUND"); tlo.inputs[0].default_value = (0.8, 0.8, 0.82, 1); tlo.inputs[1].default_value = 0.9
for nazwa, kier, moc in (("klucz", (-0.6, -1.0, 1.2), 3.0), ("wypelnienie", (1.0, -0.6, 0.6), 1.2), ("kontra", (0.2, 1.0, 1.0), 2.0)):
    l = bpy.data.lights.new(nazwa, "SUN"); l.energy = moc; o = bpy.data.objects.new(nazwa, l); sc.collection.objects.link(o)
    o.rotation_euler = Vector(kier).to_track_quat("Z", "Y").to_euler()

akcja = None
if A.ruch and arm is not None:
    ad = arm.animation_data_create()
    for t in ad.nla_tracks:                       # import GLB zostawia też ścieżki NLA – liczy się tylko jedna akcja
        t.mute = True

    def ustaw_akcje(ak):
        ad.action = ak
        if hasattr(ad, "action_slot") and ad.action_slot is None and getattr(ak, "slots", None):
            ad.action_slot = ak.slots[0]          # Blender 4.4+: akcja działa dopiero z przypisanym slotem

    def ruch_kosci(ak):
        """Największy obrót kości względem 1. klatki – import GLB potrafi zostawić aktywną pustą kopię akcji."""
        ustaw_akcje(ak); f0, f1 = (int(v) for v in ak.frame_range); sc.frame_set(f0)
        p0 = {b.name: b.matrix.to_quaternion() for b in arm.pose.bones}; m = 0.0
        for f in (f0 + (f1 - f0) // 3, f0 + 2 * (f1 - f0) // 3):
            sc.frame_set(f)
            for b in arm.pose.bones:
                m = max(m, p0[b.name].rotation_difference(b.matrix.to_quaternion()).angle)
        return m
    akcja = max(bpy.data.actions, key=ruch_kosci) if bpy.data.actions else None
    if akcja:
        ustaw_akcje(akcja)
        sc.frame_start, sc.frame_end = int(akcja.frame_range[0]), int(akcja.frame_range[1])


def ramka(klatki):
    mn = Vector((1e9,) * 3); mx = Vector((-1e9,) * 3)
    for f in klatki:
        sc.frame_set(f); dg = bpy.context.evaluated_depsgraph_get()
        for o in siatki:
            e = o.evaluated_get(dg)
            me = e.to_mesh(); krok = max(1, len(me.vertices) // 4000)
            for i in range(0, len(me.vertices), krok):
                p = o.matrix_world @ me.vertices[i].co; mn = Vector(map(min, mn, p)); mx = Vector(map(max, mx, p))
            e.to_mesh_clear()
    return mn, mx


cam_d = bpy.data.cameras.new("kamera"); cam_d.type = "ORTHO"; cam = bpy.data.objects.new("kamera", cam_d); sc.collection.objects.link(cam); sc.camera = cam


def ustaw(kat_deg, mn, mx, wys=0.15):
    c = (mn + mx) / 2; r = (mx - mn).length
    k = math.radians(kat_deg); d = Vector((math.sin(k), -math.cos(k), wys)).normalized()
    cam.location = c + d * r * 3; cam.rotation_euler = (c - cam.location).to_track_quat("-Z", "Y").to_euler()
    cam_d.ortho_scale = max(mx.z - mn.z, (mx - mn).xy.length) * 1.08; cam_d.clip_end = r * 10


if akcja:
    kl = list(range(sc.frame_start, sc.frame_end + 1, A.co)) if A.co else \
        [round(sc.frame_start + i * (sc.frame_end - sc.frame_start) / max(A.klatki - 1, 1)) for i in range(A.klatki)]
    (W / f"{A.nazwa}_ruch.json").write_text(f'{{"fps": {sc.render.fps / sc.render.fps_base}, "co": {A.co or 0}, "klatek": {len(kl)}}}')
    mn0, mx0 = ramka(kl[:1]); wys = mx0.z - mn0.z      # kamera idzie za postacią (ruch z przesunięciem), skala stała
    for n, f in enumerate(kl, 1):
        mn, mx = ramka([f]); c = (mn + mx) / 2
        ustaw(-35, Vector((c.x - wys / 2, c.y - wys / 2, mn0.z)), Vector((c.x + wys / 2, c.y + wys / 2, mx0.z)))
        cam_d.ortho_scale = wys * 1.25
        sc.frame_set(f); sc.render.filepath = str(W / f"{A.nazwa}_ruch_{n:04d}.png"); bpy.ops.render.render(write_still=True)
    print(f"@@ ruch {A.nazwa}: {akcja.name}, {len(kl)} klatek", flush=True)
else:
    if arm is not None and arm.animation_data:
        arm.animation_data.action = None
        for b in arm.pose.bones:
            b.location = (0, 0, 0); b.rotation_quaternion = (1, 0, 0, 0); b.rotation_euler = (0, 0, 0); b.scale = (1, 1, 1)
    mn, mx = ramka([sc.frame_current])
    for u in A.ujecia.split(","):
        kat = {"przod": 0, "tyl": 180, "34": -35, "lewy": 90, "prawy": -90}.get(u)
        if kat is None:
            kat = float(u)                         # dowolny kąt w stopniach, np. -25 / 25 (delikatnie z boku)
        if A.popiersie:                            # zbliżenie: od piersi w górę, ramiona w pozie T poza kadrem
            h = mx.z - mn.z; dol = mn.z + A.popiersie * h; c = (mn + mx) / 2
            szer = 0.42 * h
            b_mn = Vector((c.x - szer / 2, c.y - szer / 2, dol)); b_mx = Vector((c.x + szer / 2, c.y + szer / 2, mx.z))
            ustaw(kat, b_mn, b_mx, 0.12)
            cam_d.ortho_scale = max(mx.z - dol, szer) * 1.08
        else:
            ustaw(kat, mn, mx, 0.05 if u != "34" else 0.15)
        sc.render.filepath = str(W / f"{A.nazwa}_{u}.png"); bpy.ops.render.render(write_still=True)
    print(f"@@ statyczne {A.nazwa}: {A.ujecia}", flush=True)
print("KONIEC_RENDERU", flush=True)
