"""Matowienie GLB (szorstkość >= 1 - POLYSK, metaliczność <= POLYSK): blender -b --python matowienie.py -- <we.glb> <wy.glb> [polysk=0.10]"""
import sys as _sys_sc, pathlib as _pl_sc; _sys_sc.path.insert(0, str(_pl_sc.Path(__file__).resolve().parents[2])); from sciezki import sciezka, CODE as KOD_PROGRAMU  # noqa: E402,E401 – ścieżki: configs/sciezki.json (UI ⚙ Ścieżki)
import bpy, sys
sys.path.insert(0, str(KOD_PROGRAMU / "scripts/blender"))
from matowy import zmatow
a = sys.argv[sys.argv.index("--") + 1:]; we, wy = a[:2]; POLYSK = float(a[2]) if len(a) > 2 else 0.10
bpy.ops.wm.read_factory_settings(use_empty=True); bpy.ops.import_scene.gltf(filepath=we); zmatow(POLYSK)
bpy.ops.export_scene.gltf(filepath=wy, export_format="GLB"); print("@@ ok")
