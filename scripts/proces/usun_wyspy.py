"""Usuwa oderwane kawałki siatki: zostaje największa spójna część (wierzchołki o tej samej pozycji łączone) i części >= PROG jej wielkości.
    blender -b --factory-startup --python usun_wyspy.py -- <we.glb> <wy.glb> [prog=0.02]"""
import bpy, bmesh, sys
a = sys.argv[sys.argv.index("--") + 1:]; WE, WY = a[:2]; PROG = float(a[2]) if len(a) > 2 else 0.02
bpy.ops.wm.read_factory_settings(use_empty=True); bpy.ops.import_scene.gltf(filepath=WE); bpy.context.view_layer.update()
o = max((x for x in bpy.context.scene.objects if x.type == "MESH"), key=lambda x: len(x.data.vertices)); me = o.data
k = [tuple(round(c, 5) for c in v.co) for v in me.vertices]; ids = {}; k = [ids.setdefault(t, len(ids)) for t in k]; par = list(range(len(ids)))
def f(x):
    while par[x] != x: par[x] = par[par[x]]; x = par[x]
    return x
for e in me.edges:
    p, q = f(k[e.vertices[0]]), f(k[e.vertices[1]])
    if p != q: par[p] = q
gr = {}
for i in range(len(me.vertices)): gr.setdefault(f(k[i]), []).append(i)
w = sorted(gr.values(), key=len, reverse=True); zost = [c for c in w if len(c) >= PROG * len(w[0])]
usun = set(i for c in w if len(c) < PROG * len(w[0]) for i in c)
bm = bmesh.new(); bm.from_mesh(me); bm.verts.ensure_lookup_table(); bmesh.ops.delete(bm, geom=[bm.verts[i] for i in usun], context="VERTS"); bm.to_mesh(me); me.update()
for x in bpy.context.scene.objects: x.select_set(x == o)
bpy.context.view_layer.objects.active = o
bpy.ops.export_scene.gltf(filepath=WY, export_format="GLB", use_selection=True)
print("@@ czesci", len(w), "zostaje", len(zost), "usuniete wierzcholki", len(usun), "z", len(k))
