"""Tylko kości końcowe (palce dłoni Kosc_N, dłonie, stopy, palce stóp): usuwa ich wagi z wierzchołków leżących daleko od wierzchołka (> MIN_M i > K × odległość do najbliższej kości), normalizuje do 1.
Oryginał bez zmian. blender -b --factory-startup --python wagi_daleko.py -- <we.glb> <wy.glb> [MIN_M=0.12] [K=2.5]"""
import bpy, sys, json
import numpy as np
a_ = sys.argv[sys.argv.index("--") + 1:]; WE, WY = a_[:2]; PROC = float(a_[2]) if len(a_) > 2 else 0.08; K = float(a_[3]) if len(a_) > 3 else 2.5
bpy.ops.wm.read_factory_settings(use_empty=True); bpy.ops.import_scene.gltf(filepath=WE); bpy.context.view_layer.update()
arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
ms = [o for o in bpy.data.objects if o.type == "MESH" and (o.parent == arm or any(m.type == "ARMATURE" for m in o.modifiers))]
mw = np.array(arm.matrix_world)
import re
KONC = lambda nm: bool(re.match(r'Kosc_\d+$', nm)) or nm in ('LeftHand','RightHand','LeftFoot','RightFoot','LeftToeBase','RightToeBase')
B = {b.name: ((mw @ np.array([*b.head_local, 1]))[:3], (mw @ np.array([*b.tail_local, 1]))[:3]) for b in arm.data.bones}
def odl(p, h, t):
    u = t - h; tt = np.clip(((p - h) @ u) / max(u @ u, 1e-12), 0, 1); return np.linalg.norm(p - h - np.outer(tt, u), axis=1)
usun = zost = 0; kosci_usun = {}
for o in ms:
    me = o.data; n = len(me.vertices); co = np.empty(n * 3); me.vertices.foreach_get("co", co); co = co.reshape(-1, 3)
    co = (np.array(o.matrix_world) @ np.c_[co, np.ones(n)].T).T[:, :3]
    gn = {g.index: g.name for g in o.vertex_groups}
    D = {nm: odl(co, *B[nm]) for nm in set(gn.values()) if nm in B}
    dmin = np.min(np.stack(list(D.values())), axis=0)
    MIN_M = PROC * (co[:, 2].max() - co[:, 2].min())
    for v in me.vertices:
        ws = [(g.group, g.weight) for g in v.groups if g.weight > 1e-6 and gn.get(g.group) in D]
        if not ws: continue
        dob = [(gi, w) for gi, w in ws if not (KONC(gn[gi]) and D[gn[gi]][v.index] > MIN_M and D[gn[gi]][v.index] > K * dmin[v.index])]
        if len(dob) == len(ws): continue
        if not dob:
            gi = min(ws, key=lambda x: D[gn[x[0]]][v.index])[0]; dob = [(gi, 1.0)]
        s = sum(w for _, w in dob)
        for gi, w in ws:
            if all(gi != d[0] for d in dob):
                o.vertex_groups[gi].remove([v.index]); usun += 1; kosci_usun[gn[gi]] = kosci_usun.get(gn[gi], 0) + 1
        for gi, w in dob: o.vertex_groups[gi].add([v.index], w / s, "REPLACE")
        zost += 1
for x in bpy.data.objects: x.select_set(x == arm or x in ms)
bpy.context.view_layer.objects.active = arm
bpy.ops.export_scene.gltf(filepath=WY, export_format="GLB", use_selection=True)
print("@@", json.dumps({"wierzcholkow_poprawionych": zost, "usunietych_wag": usun, "kosci": dict(sorted(kosci_usun.items(), key=lambda x: -x[1])[:10])}, ensure_ascii=False))
