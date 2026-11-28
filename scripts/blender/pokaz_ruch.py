"""Podgląd szkieletu w ruchu: wczytuje zriggowane modele obok siebie i zapętla prostą animację testową
(każda gałąź szkieletu buja się płynnie tam i z powrotem, z przesunięciem w fazie). Tylko do oglądania.

    blender --background --python pokaz_ruch.py -- model1.glb [ruch.bvh ...] podglad.blend   (scena do pliku)
    blender podglad.blend --python odtworz.py                                     (okno z odtwarzaniem)
(pliki .bvh – np. z Kimodo – odtwarzane z własną animacją)
"""
import math
import sys

import bpy

_arg = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
pliki = [a for a in _arg if a.lower().endswith((".glb", ".gltf", ".bvh"))]
ZAPISZ = next((a for a in _arg if a.lower().endswith(".blend")), None)   # tryb bez okna: zbuduj scenę i zapisz
KLATKI = 96            # 4 s przy 24 fps
AMPLITUDA = math.radians(22)

bpy.ops.wm.read_homefile(use_empty=True)
sc = bpy.context.scene
sc.frame_start, sc.frame_end = 1, KLATKI
sc.render.fps = 24

def wczytaj():
    """Import i animacja – dopiero gdy okno jest gotowe (import glTF potrzebuje pełnego kontekstu)."""
    x = 0.0
    for nr, plik in enumerate(pliki):
        przed = set(bpy.data.objects)
        if plik.lower().endswith(".bvh"):
            # ruch z Kimodo: własna animacja z pliku, bez bujania testowego
            bpy.ops.import_anim.bvh(filepath=plik, global_scale=0.01, update_scene_fps=True, update_scene_duration=True)
            arm = next(o for o in bpy.data.objects if o not in przed)
            arm.location.x = x
            x += 1.2
            continue
        bpy.ops.import_scene.gltf(filepath=plik)
        nowe = [o for o in bpy.data.objects if o not in przed]
        arm = next((o for o in nowe if o.type == "ARMATURE"), None)
        if arm is None:
            continue
        zbedne = [o for o in nowe if o.type == "MESH" and not any(m.type == "ARMATURE" for m in o.modifiers)]
        nowe = [o for o in nowe if o not in zbedne]
        for o in zbedne:
            bpy.data.objects.remove(o, do_unlink=True)    # kulka-wskaźnik kości z importu glTF
        korzen = arm
        while korzen.parent is not None:
            korzen = korzen.parent
        szer = max(o.dimensions.x for o in nowe if o.type == "MESH")
        korzen.location.x = x + szer / 2
        x += szer + 0.6
        # początki gałęzi = dzieci kości, które się rozgałęziają (ręce, nogi, szyja, ogon...)
        poczatki = [c for b in arm.data.bones if len(b.children) > 1 for c in b.children]
        for i, kb in enumerate(poczatki):
            pb = arm.pose.bones[kb.name]
            pb.rotation_mode = "XYZ"
            faza = i * 0.9
            for k in range(0, KLATKI + 1, 6):
                kat = AMPLITUDA * math.sin(2 * math.pi * k / KLATKI + faza)
                pb.rotation_euler = (kat, 0, kat * 0.4)
                pb.keyframe_insert("rotation_euler", frame=k + 1)
        if arm.animation_data and arm.animation_data.action:
            for fc in getattr(arm.animation_data.action, "fcurves", []):
                fc.modifiers.new("CYCLES")




def start():
    """Po otwarciu okna: wczytanie modeli, kolory materiałów, widok na wszystko, odtwarzanie w pętli."""
    for okno in bpy.context.window_manager.windows:
        for obszar in okno.screen.areas:
            if obszar.type == "VIEW_3D":
                for s in obszar.spaces:
                    if s.type == "VIEW_3D":
                        s.shading.type = "MATERIAL"
                        s.overlay.show_bones = True
                region = next(r for r in obszar.regions if r.type == "WINDOW")
                with bpy.context.temp_override(window=okno, area=obszar, region=region):
                    wczytaj()
                    bpy.ops.view3d.view_all()
                    bpy.ops.screen.animation_play()
                return None
    return 0.5


if bpy.app.background:
    # Bez okna: scena do pliku .blend – okno otwiera go potem z odtworz.py (bez ekranu startowego Blendera,
    # który przy pustym starcie przykrywał podgląd, a kliknięty ładował domyślną scenę z sześcianem).
    wczytaj()
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=ZAPISZ)
else:
    bpy.app.timers.register(start, first_interval=1.0)
