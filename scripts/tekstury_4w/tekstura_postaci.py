import sys as _sys_sc, pathlib as _pl_sc; _sys_sc.path.insert(0, str(_pl_sc.Path(__file__).resolve().parents[2])); from sciezki import sciezka, CODE as KOD_PROGRAMU  # noqa: E402,E401 – ścieżki: configs/sciezki.json (UI ⚙ Ścieżki)
# Tekstura z 4 widoków dla jednej postaci w żywym Blenderze (MCP, exec) albo bez okna (tekstura_tlo.py).
# Wejście (zmienne przed exec): ID (np. "npc_gl_02").
# Wymaga obrazów z przygotuj_postac.py w <output>/05_tekstury/4widoki/<ID>/.
# 1. osobna scena tx_<ID> z bryłą ze szkieletem we wzroście (04_szkielet/<ID>/<ID>_wzrost.glb)
# 2. twarz: udział rzutu z przodu po położeniu (atrybut wymus_przod) – jak zwykły rzut, bez łat na fragmentach siatki
# 3. warstwy tekstura_warstwy.py (TRELLIS -> profile -> tył -> przód), wypalenie do nowej tekstury (stara zastąpiona)
# 4. zapis <ID>_tekstura_4k.png i <ID>_tekstura.glb; WYNIK
import json
import os
import time
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

t0 = time.monotonic()
OUT = Path(__import__("os").environ.get("PIPELINE_OUT") or str(sciezka("output_domyslny", wymagana=True)))
K = Path(os.environ.get("KATALOG_4W", OUT / "05_tekstury" / "4widoki")) / ID
TU = KOD_PROGRAMU / "scripts/tekstury_4w"

# 1. scena – poprzednie sceny tx_* usuwane (pamięć: obrazy 4k)
for s in [s for s in bpy.data.scenes if s.name.startswith("tx_")]:
    for ob in list(s.objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    bpy.data.scenes.remove(s)
for img in [i for i in bpy.data.images if i.users == 0]:
    bpy.data.images.remove(img)
if bpy.context.window:
    sc = bpy.data.scenes.new(f"tx_{ID}")
    bpy.context.window.scene = sc
else:                         # Blender bez okna (-b, tekstura_tlo.py): bieżąca scena, wyczyszczona
    sc = bpy.context.scene
    for ob in list(sc.objects):
        bpy.data.objects.remove(ob, do_unlink=True)
    bpy.context.view_layer.update()
przed = set(bpy.data.objects)
_w = K / f"{ID}_wzrost.glb"
bpy.ops.import_scene.gltf(filepath=str(_w if _w.exists() else OUT / "04_szkielet" / ID / f"{ID}_wzrost.glb"))
nowe = [x for x in bpy.data.objects if x not in przed]
for x in list(nowe):          # kształty kości z importu GLB – nie są częścią postaci
    if x.type == "MESH" and x.parent is None and not any(m.type == "ARMATURE" for m in x.modifiers) and len(x.data.vertices) < 2000:   # bryła bez szkieletu (wzrost.glb z 4widoki) zostaje
        nowe.remove(x); bpy.data.objects.remove(x, do_unlink=True)
bpy.context.view_layer.update()   # bez okna lista obiektów warstwy nie odświeża się sama po usunięciu
o = next(x for x in nowe if x.type == "MESH"); o.name = ID
mat = o.data.materials[0]
bc = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED").inputs["Base Color"].links[0].from_node
bc.image.name = f"{ID}_trellis"
cel = bpy.data.images.new(f"{ID}_tekstura_4k", 4096, 4096, alpha=False)
me = o.data; nv = len(me.vertices)
co = np.empty(nv * 3, np.float32); me.vertices.foreach_get("co", co); co = co.reshape(-1, 3)
T = {"wczytanie": time.monotonic() - t0}

# 2. obszar twarzy – wartości ustalone na kowalu (1,78 m, głowa 0,268 m), skala wg długości głowy ze szkieletu
#    (nasada kości Head -> czubek), nie wzrostu: dzieci i stwory mają inne proporcje głowy do ciała
t = time.monotonic()
h = float(co[:, 2].max())
szk = next((x for x in nowe if x.type == "ARMATURE" and "Head" in x.data.bones), None)
s = (h - (szk.matrix_world @ szk.data.bones["Head"].head_local).z) / 0.268 if szk else h / 1.78
H = 1.78 * s                  # „wzrost kowala” w skali tej głowy – progi poniżej liczone od czubka głowy
glowa = co[:, 2] > h - 0.16 * H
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
A = np.clip((1 / np.sqrt(1 + gx ** 2 + gz ** 2) - 0.25) / 0.25, 0, 1)      # zwrócone do przodu
A *= np.clip((zs[:, None] - (h - 0.149 * H)) / (0.012 * s), 0, 1)           # dół: broda, bez kołnierza
A[np.isnan(F)] = 0
for _ in range(4):
    A = filt(A, 3, np.mean)
A = A * A * (3 - 2 * A)
ix = np.clip(np.round((co[:, 0] - xs[0]) / G).astype(int), 0, len(xs) - 1)
iz = np.clip(np.round((co[:, 2] - zs[0]) / G).astype(int), 0, len(zs) - 1)
w = np.where((np.abs(co[:, 0] - cx) < 0.09 * s) & (co[:, 2] > zs[0]) & (co[:, 1] < cy), A[iz, ix], 0)
b = np.clip((0.085 * s - np.abs(co[:, 0] - cx)) / (0.025 * s), 0, 1); w *= b * b * (3 - 2 * b)  # łagodne zejście na boki głowy
at = me.attributes.get("wymus_przod") or me.attributes.new("wymus_przod", "FLOAT", "POINT")
at.data.foreach_set("value", w.astype(np.float32))
T["twarz"] = time.monotonic() - t

# 3. warstwy i wypalenie
KADR = json.loads((K / "kadr.json").read_text())["kadr_m"] if (K / "kadr.json").exists() else 2.0    # z wzorce_postaci.py
ns_ = {"OBIEKT": ID, "KATALOG": str(K) + "/", "TRELLIS": f"{ID}_trellis", "CEL": cel.name, "KADR": KADR}
exec(compile(open(TU / "tekstura_warstwy.py").read(), str(TU / "tekstura_warstwy.py"), "exec"), ns_)
T.update(ns_["WYNIK"]["czasy_s"])

# 4. materiał wynikowy: tylko nowa tekstura; zapis
m = bpy.data.materials.new(ID); m.use_nodes = True
N = m.node_tree.nodes; bsdf = next(n for n in N if n.type == "BSDF_PRINCIPLED")
tx = N.new("ShaderNodeTexImage"); tx.image = cel
m.node_tree.links.new(tx.outputs[0], bsdf.inputs["Base Color"]); bsdf.inputs["Roughness"].default_value = 0.85
o.data.materials[0] = m
cel.filepath_raw = str(K / f"{ID}_tekstura_4k.png"); cel.file_format = "PNG"; cel.save()
for ob in bpy.context.view_layer.objects:
    ob.select_set(ob == o or ob == o.parent)
bpy.ops.export_scene.gltf(filepath=str(K / f"{ID}_tekstura.glb"), export_format="GLB", use_selection=True, use_active_scene=True)
cel_glowa = bpy.data.objects.new("cel_glowa", None); sc.collection.objects.link(cel_glowa)
cel_glowa.location = (cx, cy - 0.06 * s, h - 0.13 * s)
WYNIK = {"id": ID, "wzrost": round(h, 3), "skala_glowy": round(s, 3), "kadr_m": KADR, "twarz_wierzcholki": int((w > 0.5).sum()), "pokrycie": ns_["WYNIK"]["pokrycie"],
         "czasy_s": {k: round(v, 1) for k, v in T.items()}, "razem_s": round(time.monotonic() - t0, 1)}
