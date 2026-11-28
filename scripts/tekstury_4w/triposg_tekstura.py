import sys as _sys_sc, pathlib as _pl_sc; _sys_sc.path.insert(0, str(_pl_sc.Path(__file__).resolve().parents[2])); from sciezki import sciezka, CODE as KOD_PROGRAMU  # noqa: E402,E401 – ścieżki: configs/sciezki.json (UI ⚙ Ścieżki)
# Tekstura bryły TripoSG (bez tekstury własnej) metodą warstw. Exec w żywym Blenderze po triposg_przygotuj.py i dopasowaniu widoków.
# Wejście: ID, WY (katalog z wzorcami i <widok>_rej.png / _rej_odl.png).
# 1. baza zamiast tekstury TRELLIS: mieszanka 4 rzutów wagą (n·kierunek)^4 – pokrywa całą bryłę (też miejsca niewidoczne)
# 2. twarz po położeniu (wymus_przod), jak w tekstura_postaci.py
# 3. warstwy tekstura_warstwy.py (baza -> profile -> tył -> przód), wypalenie; zapis <ID>_triposg_tekstura_4k.png i .glb
import time
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

t0 = time.monotonic()
TU = KOD_PROGRAMU / "scripts/tekstury_4w"
K = Path(WY)
sc = bpy.data.scenes[f"txs_{ID}"]; bpy.context.window.scene = sc
o = sc.objects[ID]; me = o.data; nv = len(me.vertices)
co = np.empty(nv * 3, np.float32); me.vertices.foreach_get("co", co); co = co.reshape(-1, 3)
no = np.empty(nv * 3, np.float32); me.vertices.foreach_get("normal", no); no = no.reshape(-1, 3)
WIDOKI = [("profil_lewy", (1, 0, 0), (0, 1, 0)), ("profil_prawy", (-1, 0, 0), (0, -1, 0)),
          ("tyl", (0, 1, 0), (-1, 0, 0)), ("przod", (0, -1, 0), (1, 0, 0))]


def obraz(plik):
    nazwa = f"{ID}_{plik}"
    if nazwa in bpy.data.images:
        bpy.data.images.remove(bpy.data.images[nazwa])
    img = bpy.data.images.load(str(K / plik)); img.name = nazwa
    return img


# 1. baza
w = np.stack([np.clip(no @ np.array(d, np.float32), 0, 1) ** 4 for _, d, _ in WIDOKI], 1) + 1e-4
w /= w.sum(1, keepdims=True)
for k, (n, _, _) in enumerate(WIDOKI):
    at = me.attributes.get(f"b_{n}") or me.attributes.new(f"b_{n}", "FLOAT", "POINT"); at.data.foreach_set("value", w[:, k].astype(np.float32))
baza = bpy.data.images.get(f"{ID}_baza") or bpy.data.images.new(f"{ID}_baza", 4096, 4096, alpha=False)
m = bpy.data.materials.new(f"{ID}_bake_baza"); m.use_nodes = True
N = m.node_tree.nodes; L = m.node_tree.links
for x in list(N):
    N.remove(x)
geo = N.new("ShaderNodeNewGeometry"); sep = N.new("ShaderNodeSeparateXYZ"); L.new(geo.outputs["Position"], sep.inputs[0])
mv = N.new("ShaderNodeMapRange"); mv.inputs[1].default_value, mv.inputs[2].default_value = -0.11, 1.89
mv.inputs[3].default_value, mv.inputs[4].default_value = 0, 1; L.new(sep.outputs[2], mv.inputs[0])
suma = None
for n, d, r in WIDOKI:
    dp = N.new("ShaderNodeVectorMath"); dp.operation = "DOT_PRODUCT"; L.new(geo.outputs["Position"], dp.inputs[0]); dp.inputs[1].default_value = r
    mu = N.new("ShaderNodeMapRange"); mu.inputs[1].default_value, mu.inputs[2].default_value = -1, 1
    mu.inputs[3].default_value, mu.inputs[4].default_value = 0, 1; L.new(dp.outputs["Value"], mu.inputs[0])
    cc = N.new("ShaderNodeCombineXYZ"); L.new(mu.outputs[0], cc.inputs[0]); L.new(mv.outputs[0], cc.inputs[1])
    tx = N.new("ShaderNodeTexImage"); tx.image = obraz(f"{n}_rej.png"); tx.interpolation = "Cubic"; tx.extension = "EXTEND"
    L.new(cc.outputs[0], tx.inputs[0])
    al = N.new("ShaderNodeAttribute"); al.attribute_name = f"b_{n}"
    sk = N.new("ShaderNodeVectorMath"); sk.operation = "SCALE"; L.new(tx.outputs["Color"], sk.inputs[0]); L.new(al.outputs["Fac"], sk.inputs["Scale"])
    if suma is None:
        suma = sk.outputs[0]
    else:
        ad = N.new("ShaderNodeVectorMath"); ad.operation = "ADD"; L.new(suma, ad.inputs[0]); L.new(sk.outputs[0], ad.inputs[1]); suma = ad.outputs[0]
em = N.new("ShaderNodeEmission"); L.new(suma, em.inputs[0])
out = N.new("ShaderNodeOutputMaterial"); L.new(em.outputs[0], out.inputs[0])
tc = N.new("ShaderNodeTexImage"); tc.image = baza; N.active = tc
gotowy = me.materials[0]; me.materials[0] = m
for ob in bpy.context.view_layer.objects:
    ob.select_set(False)
o.select_set(True); bpy.context.view_layer.objects.active = o
sc.render.engine = "CYCLES"; sc.cycles.device = "CPU"; sc.cycles.samples = 1
bpy.ops.object.bake(type="EMIT")
me.materials[0] = gotowy
T = {"baza": time.monotonic() - t0}

# 2. twarz po położeniu (jak tekstura_postaci.py)
t = time.monotonic()
h = float(co[:, 2].max()); s = h / 1.78
glowa = co[:, 2] > h - 0.16 * h
cx, cy = float(np.median(co[glowa, 0])), float(np.median(co[glowa, 1]))
G = 0.001
xs = np.arange(cx - 0.09 * s, cx + 0.09 * s + 1e-9, G); zs = np.arange(h - 0.30 * s, h + 1e-9, G)
bvh = BVHTree.FromPolygons([v.co for v in me.vertices], [p.vertices for p in me.polygons])
F = np.full((len(zs), len(xs)), np.nan)
for j, z in enumerate(zs):
    for i, x in enumerate(xs):
        hit = bvh.ray_cast(Vector((x, -3.0, z)), Vector((0, 1, 0)))
        if hit[0] is not None and hit[0].y < cy + 0.05:
            F[j, i] = -hit[0].y


def filt(A, r, f):
    return f(np.stack([np.roll(np.roll(A, dy, 0), dx, 1) for dy in range(-r, r + 1) for dx in range(-r, r + 1)]), axis=0)


Fs = np.where(np.isnan(F), np.nanmin(F), F)
for _ in range(4):
    Fs = filt(Fs, 3, np.mean)
gz, gx = np.gradient(Fs, G)
A = np.clip((1 / np.sqrt(1 + gx ** 2 + gz ** 2) - 0.25) / 0.25, 0, 1)
A *= np.clip((zs[:, None] - (h - 0.149 * h)) / (0.012 * s), 0, 1)
A[np.isnan(F)] = 0
for _ in range(4):
    A = filt(A, 3, np.mean)
A = A * A * (3 - 2 * A)
ix = np.clip(np.round((co[:, 0] - xs[0]) / G).astype(int), 0, len(xs) - 1)
iz = np.clip(np.round((co[:, 2] - zs[0]) / G).astype(int), 0, len(zs) - 1)
wf = np.where((np.abs(co[:, 0] - cx) < 0.09 * s) & (co[:, 2] > zs[0]) & (co[:, 1] < cy), A[iz, ix], 0)
b = np.clip((0.085 * s - np.abs(co[:, 0] - cx)) / (0.025 * s), 0, 1); wf *= b * b * (3 - 2 * b)
at = me.attributes.get("wymus_przod") or me.attributes.new("wymus_przod", "FLOAT", "POINT")
at.data.foreach_set("value", wf.astype(np.float32))
T["twarz"] = time.monotonic() - t

# 3. warstwy
cel = bpy.data.images.get(f"{ID}_triposg_tekstura_4k") or bpy.data.images.new(f"{ID}_triposg_tekstura_4k", 4096, 4096, alpha=False)
ns_ = {"OBIEKT": ID, "KATALOG": str(K) + "/", "TRELLIS": baza.name, "CEL": cel.name, "FADE": 0.02}
exec(compile(open(TU / "tekstura_warstwy.py").read(), str(TU / "tekstura_warstwy.py"), "exec"), ns_)
T.update(ns_["WYNIK"]["czasy_s"])
mt = bpy.data.materials.new(f"{ID}_triposg"); mt.use_nodes = True
Nn = mt.node_tree.nodes; bsdf = next(n for n in Nn if n.type == "BSDF_PRINCIPLED")
tx = Nn.new("ShaderNodeTexImage"); tx.image = cel
mt.node_tree.links.new(tx.outputs[0], bsdf.inputs["Base Color"]); bsdf.inputs["Roughness"].default_value = 0.85
me.materials[0] = mt
cel.filepath_raw = str(K / f"{ID}_triposg_tekstura_4k.png"); cel.file_format = "PNG"; cel.save()
for ob in bpy.context.view_layer.objects:
    ob.select_set(ob == o)
bpy.ops.export_scene.gltf(filepath=str(K / f"{ID}_triposg_tekstura.glb"), export_format="GLB", use_selection=True, use_active_scene=True)
WYNIK = {"id": ID, "pokrycie": ns_["WYNIK"]["pokrycie"], "czasy_s": {k: round(v, 1) for k, v in T.items()}, "razem_s": round(time.monotonic() - t0, 1)}
