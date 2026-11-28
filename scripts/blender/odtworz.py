"""Otwarta scena (.blend) od razu w podglądzie: kolory materiałów, widok na wszystko, odtwarzanie animacji w pętli.

    blender scena.blend --python odtworz.py
"""
import bpy


def start():
    for okno in bpy.context.window_manager.windows:
        for obszar in okno.screen.areas:
            if obszar.type != "VIEW_3D":
                continue
            for s in obszar.spaces:
                if s.type == "VIEW_3D":
                    s.shading.type = "MATERIAL"
            region = next(r for r in obszar.regions if r.type == "WINDOW")
            with bpy.context.temp_override(window=okno, area=obszar, region=region):
                bpy.ops.view3d.view_all()
                bpy.ops.screen.animation_play()
            return None
    return 0.5


bpy.context.preferences.view.show_splash = False      # tylko w tej sesji – bez ekranu startowego
bpy.app.timers.register(start, first_interval=1.5)
