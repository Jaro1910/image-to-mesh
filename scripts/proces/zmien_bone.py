"""Nazwy kości bone_N -> Kosc_N (Unreal przy bone_N gubi Root) + grupy wierzchołków; Root dodany, gdy go brak. Plik nadpisywany.
    blender -b --factory-startup --python zmien_bone.py -- <szkielet.glb> ..."""
import sys as _sys_sc, pathlib as _pl_sc; _sys_sc.path.insert(0, str(_pl_sc.Path(__file__).resolve().parents[2])); from sciezki import sciezka, CODE as KOD_PROGRAMU  # noqa: E402,E401 – ścieżki: configs/sciezki.json (UI ⚙ Ścieżki)
import sys
import bpy
sys.path.insert(0, str(KOD_PROGRAMU / "scripts/blender"))
for g in sys.argv[sys.argv.index("--") + 1:]:
    bpy.ops.wm.read_factory_settings(use_empty=True); bpy.ops.import_scene.gltf(filepath=g); bpy.context.view_layer.update()
    a = next(o for o in bpy.data.objects if o.type == "ARMATURE"); ms = [x for x in bpy.data.objects if x.type == "MESH"]; n = 0
    for b in a.data.bones:
        if b.name.startswith("bone_"): b.name = "Kosc_" + b.name[5:]; n += 1
    for o in ms:
        for vg in o.vertex_groups:
            if vg.name.startswith("bone_"): vg.name = "Kosc_" + vg.name[5:]
    if "Root" not in a.data.bones:
        from nazwy_kosci import dodaj_root; dodaj_root(a)
    for x in bpy.data.objects: x.select_set(x is a or x in ms)
    bpy.ops.export_scene.gltf(filepath=g, export_format="GLB", use_selection=True)
    print("@@", g, "zmienione kości:", n, flush=True)
