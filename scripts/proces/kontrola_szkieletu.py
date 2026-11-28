"""Kontrola postaci ze szkieletem pod Unreala: nazwy (bone_N), jeden korzeń Root w (0,0,0), Hips/Head/dłonie/stopy, piwot (środek XY, dół z=0),
wzrost vs configs/wzrost_postaci.json, przód (-Y), wagi (bez wag, maks. 4 wpływy) – tylko siatki podpięte pod szkielet.
    blender -b --factory-startup --python kontrola_szkieletu.py -- <wynik.json> <szkielet.glb> ..."""
import sys as _sys_sc, pathlib as _pl_sc; _sys_sc.path.insert(0, str(_pl_sc.Path(__file__).resolve().parents[2])); from sciezki import sciezka, CODE as KOD_PROGRAMU  # noqa: E402,E401 – ścieżki: configs/sciezki.json (UI ⚙ Ścieżki)
import bpy, json, glob, os, re, sys
from mathutils import Vector
W = json.load(open(sciezka("tabela_wzrostu", wymagana=True))); ARG = sys.argv[sys.argv.index("--") + 1:]; WY = ARG[0]; PLIKI = ARG[1:]
wyn = {}
for g in PLIKI:
    j = os.path.dirname(g) + ".json"; r = json.load(open(j)) if os.path.exists(j) else {}; s = os.path.basename(os.path.dirname(g)); ID = r.get("manifest_id") or s.upper().replace("_", "-")
    bpy.ops.wm.read_factory_settings(use_empty=True); bpy.ops.import_scene.gltf(filepath=g); bpy.context.view_layer.update()
    a = next((o for o in bpy.data.objects if o.type == "ARMATURE"), None); ms = [o for o in bpy.data.objects if o.type == "MESH" and (o.parent == a or any(m.type == "ARMATURE" for m in o.modifiers))]
    b = []; nazwy = [x.name for x in a.data.bones] if a else []
    if not a: b.append("brak szkieletu")
    zle = [n for n in nazwy if re.match(r"bone_\d+$", n)]
    if zle: b.append(f"nazwy bone_N: {len(zle)}")
    kor = [x for x in a.data.bones if x.parent is None] if a else []
    if [x.name for x in kor] != ["Root"]: b.append(f"korzenie {[x.name for x in kor]}")
    elif (a.matrix_world @ kor[0].head_local).length > 0.01: b.append("Root poza (0,0,0)")
    for n in ("Hips", "Head", "LeftHand", "RightHand", "LeftFoot", "RightFoot"):
        if n not in nazwy: b.append(f"brak {n}")
    pk = [o.matrix_world @ v.co for o in ms for v in o.data.vertices]
    mn = Vector([min(p[i] for p in pk) for i in range(3)]); mx = Vector([max(p[i] for p in pk) for i in range(3)])
    if abs((mn.x + mx.x) / 2) > 0.05 or abs((mn.y + mx.y) / 2) > 0.05: b.append(f"piwot XY {round((mn.x+mx.x)/2,3)},{round((mn.y+mx.y)/2,3)}")
    if abs(mn.z) > 0.01: b.append(f"dół z={mn.z:.3f}")
    h = mx.z - mn.z
    if ID in W and abs(h - W[ID]) > 0.02 * W[ID]: b.append(f"wzrost {h:.2f} != {W[ID]}")
    if a and "LeftFoot" in nazwy and "LeftToeBase" in nazwy:
        if (a.matrix_world @ a.data.bones["LeftToeBase"].tail_local).y > (a.matrix_world @ a.data.bones["LeftFoot"].head_local).y: b.append("przód nie w -Y")
    bez = maks = 0
    for o in ms:
        for v in o.data.vertices:
            gs = [x for x in v.groups if x.weight > 1e-4]; bez += not gs; maks = max(maks, len(gs))
    if bez: b.append(f"bez wag: {bez}")
    if maks > 4: b.append(f"maks. wpływów {maks}")
    wyn[ID] = {"slug": s, "kosci": len(nazwy), "bone_N": len(zle), "wzrost_m": round(h, 3), "bledy": b}
    print("@@", ID, "OK" if not b else "BŁĘDY", b, flush=True)
json.dump(wyn, open(WY, "w"), ensure_ascii=False, indent=1)
