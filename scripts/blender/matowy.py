"""Matowe materiały: połysk najwyżej `polysk` (domyślnie 5 %) – szorstkość >= 1 - polysk, metaliczność <= polysk.

TRELLIS i Hunyuan Paint zapisują szorstkość/metaliczność w teksturze glTF metallicRoughness (G = szorstkość,
B = metaliczność); część powierzchni wychodzi prawie lustrzana (szorstkość 0,02–0,3). Tu każdy piksel tej tekstury
(albo stała wartość materiału) jest obcinany do progu. Kolor, normalne i alfa bez zmian.

Moduł (clean_mesh.py):  from matowy import zmatow; raport = zmatow(0.05)
Osobno (po Hunyuan Paint, plik nadpisywany):
    blender --background --factory-startup --python matowy.py -- --wejscie model.glb [--wyjscie model.glb] [--polysk 0.05]
"""
import sys

import bpy
import numpy as np


def _obraz_kanalu(gniazdo):
    """(obraz, indeks kanału) dla gniazda zasilanego przez Separate Color z tekstury; None, gdy gniazdo niepodłączone
    albo zasilane czymś innym."""
    if not gniazdo.is_linked:
        return None
    link = gniazdo.links[0]
    n = link.from_node
    if n.type == "SEPARATE_COLOR" and n.inputs[0].is_linked and n.inputs[0].links[0].from_node.type == "TEX_IMAGE":
        img = n.inputs[0].links[0].from_node.image
        return (img, {"Red": 0, "Green": 1, "Blue": 2}.get(link.from_socket.name)) if img else None
    if n.type == "TEX_IMAGE" and n.image:
        return n.image, {"Color": 0, "Alpha": 3}.get(link.from_socket.name, 0)
    return None


def zmatow(polysk: float = 0.05) -> list[dict]:
    """Obcina połysk we wszystkich materiałach sceny. Zwraca raport per materiał (przed -> po)."""
    min_szorstkosc = 1.0 - polysk
    zmiany = {}                                         # obraz -> {kanał: (min, maks)} – obraz wspólny dla kilku materiałów raz
    raport = []
    for mat in bpy.data.materials:
        if not mat.use_nodes:
            continue
        bsdf = next((n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
        if bsdf is None:
            continue
        wpis = {"material": mat.name}
        for nazwa, dolna, gorna in (("Roughness", min_szorstkosc, 1.0), ("Metallic", 0.0, polysk)):
            gn = bsdf.inputs[nazwa]
            zr = _obraz_kanalu(gn)
            if zr is None:
                if gn.is_linked:                        # inny węzeł (np. MATH) – odcinamy i ustawiamy stałą na progu
                    mat.node_tree.links.remove(gn.links[0])
                    gn.default_value = dolna if nazwa == "Roughness" else 0.0
                    wpis[nazwa] = "odłączone -> stała"
                else:
                    przed = float(gn.default_value)
                    gn.default_value = min(max(przed, dolna), gorna)
                    wpis[nazwa] = f"stała {przed:.3f} -> {gn.default_value:.3f}"
                continue
            img, k = zr
            zmiany.setdefault(img.name, {})[k] = (dolna, gorna)
            wpis[nazwa] = f"tekstura {img.name}, kanał {'RGBA'[k]}"
        raport.append(wpis)
    for nazwa_img, kanaly in zmiany.items():
        img = bpy.data.images[nazwa_img]
        if img.size[0] == 0:
            continue
        px = np.empty(img.size[0] * img.size[1] * 4, dtype=np.float32)
        img.pixels.foreach_get(px)
        px = px.reshape(-1, 4)
        for k, (dolna, gorna) in kanaly.items():
            przed = (float(px[:, k].min()), float(px[:, k].mean()))
            np.clip(px[:, k], dolna, gorna, out=px[:, k])
            for w in raport:
                for pole in ("Roughness", "Metallic"):
                    if w.get(pole) == f"tekstura {nazwa_img}, kanał {'RGBA'[k]}":
                        w[pole] += f": min {przed[0]:.2f} śr {przed[1]:.2f} -> min {float(px[:, k].min()):.2f} śr {float(px[:, k].mean()):.2f}"
        img.pixels.foreach_set(px.ravel())
        img.update()
        img.pack()                                       # eksporter glTF bierze zmienione piksele, nie stary plik
    return raport


if __name__ == "__main__":
    import argparse
    import json
    argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    p = argparse.ArgumentParser()
    p.add_argument("--wejscie", required=True)
    p.add_argument("--wyjscie")
    p.add_argument("--polysk", type=float, default=0.05)
    a = p.parse_args(argv)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=a.wejscie)
    r = zmatow(a.polysk)
    bpy.ops.export_scene.gltf(filepath=a.wyjscie or a.wejscie, export_format="GLB")
    print("@@ " + json.dumps({"matowosc": {"polysk_max": a.polysk, "materialy": r}}, ensure_ascii=False))
