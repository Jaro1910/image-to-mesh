"""Ruch z Kimodo (BVH, szkielet SOMA) -> postać ludzka zriggowana przez SkinTokens. Karta 5 UI.

    blender --background --python animuj_kimodo.py -- --model postac.glb --wyjscie <katalog> ruch1.bvh [ruch2.bvh ...]

1. Automatyczne nazwanie kości (bez LLM): szkielet SkinTokens -> nazwy SOMA z Kimodo (Hips, Spine1, Chest, Neck1, Head,
   LeftArm, LeftForeArm, LeftHand, LeftLeg, LeftShin, LeftFoot...). Reguły z geometrii postaci w spoczynku:
   korzeń z >=3 gałęziami = biodra; gałąź w górę = kręgosłup do rozgałęzienia (klatka); z klatki w górę = szyja/głowa,
   na boki = ręce; z bioder w dół = nogi; strona z położenia (postać patrzy w -Y, jej lewa strona to +X).
2. Retarget: każda nazwana kość dostaje w każdej klatce ten sam kierunek (staw -> staw dziecka) co kość w Kimodo;
   biodra – pełna orientacja (góra + oś bioder) i przesunięcie przeskalowane do wysokości bioder postaci.
3. Wynik w <katalog>/: <id>.glb (siatka + szkielet + wszystkie ruchy jako osobne animacje), podglad_ruchow.blend
   (kopie postaci obok siebie, każda w innym ruchu), raport.json (mapowanie kości, ruchy, klatki).
"""
import argparse
import json
import sys
from pathlib import Path

import bpy
from mathutils import Matrix, Quaternion, Vector

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
parser = argparse.ArgumentParser()
parser.add_argument("--model", required=True)
parser.add_argument("--wyjscie", required=True)
parser.add_argument("--id", default=None, help="nazwa wyniku (domyślnie nazwa pliku modelu)")
parser.add_argument("--fbx", action="store_true", help="zapisz też FBX (wszystkie klipy)")
parser.add_argument("--w_miejscu", action="store_true", help="ruch w miejscu – bez przesuwania postaci w poziomie")
parser.add_argument("ruchy", nargs="+")
args = parser.parse_args(argv)
cel = Path(args.wyjscie)
cel.mkdir(parents=True, exist_ok=True)
ident = args.id or Path(args.model).stem

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=args.model)
arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
siatki = [o for o in bpy.data.objects if o.type == "MESH" and any(m.type == "ARMATURE" for m in o.modifiers)]
MW = arm.matrix_world


# ---------- 1. nazwy kości (wspólny moduł nazwy_kosci.py) ----------
sys.path.insert(0, str(Path(__file__).resolve().parent))
from nazwy_kosci import nazwij, nazwij_palce, PALCE  # noqa: E402

def glowa(b):
    return MW @ b.head_local

if "Hips" in arm.data.bones:                          # już nazwany (np. w karcie 4)
    mapa = {}
else:
    try:
        mapa = nazwij(arm)
    except ValueError as e:
        sys.exit(str(e))
mapa_palce, uwagi_palce = nazwij_palce(arm)           # 28.11.2026: palce też w ruchu (SkinTokens robi ich kości bez nazw)
mapa.update(mapa_palce)
print("NAZWY:", json.dumps(mapa), "| palce:", len(mapa_palce), "kości", "| uwagi:", uwagi_palce)

# ---------- 2. retarget ----------
# kość postaci -> (staw Kimodo, staw dziecka Kimodo) wyznaczające kierunek
KIERUNKI = {"Spine1": ("Spine1", "Spine2"), "Spine2": ("Spine2", "Chest"), "Chest": ("Chest", "Neck1"),
            "Neck1": ("Neck1", "Head"), "Neck2": ("Neck2", "Head"), "Head": ("Head", "HeadEnd")}
for s in ("Left", "Right"):
    KIERUNKI.update({s + "Shoulder": (s + "Shoulder", s + "Arm"), s + "Arm": (s + "Arm", s + "ForeArm"),
                     s + "ForeArm": (s + "ForeArm", s + "Hand"), s + "Hand": (s + "Hand", s + "HandMiddle1"),
                     s + "Leg": (s + "Leg", s + "Shin"), s + "Shin": (s + "Shin", s + "Foot"),
                     s + "Foot": (s + "Foot", s + "ToeBase"), s + "ToeBase": (s + "ToeBase", s + "ToeEnd")})
    KIERUNKI.update({f"{s}HandThumb{k}": (f"{s}HandThumb{k}", f"{s}HandThumb{k + 1}" if k < 3 else f"{s}HandThumbEnd") for k in (1, 2, 3)})
    for pal in PALCE:                                 # Kimodo: 4 stawy na palec; postać zwykle 3 kości – 3. kość idzie za kierunkiem 3 -> 4
        KIERUNKI.update({f"{s}Hand{pal}{k}": (f"{s}Hand{pal}{k}", f"{s}Hand{pal}{k + 1}" if k < 4 else f"{s}Hand{pal}End") for k in (1, 2, 3, 4)})
pb = arm.pose.bones
dziecko = {}                                          # kość postaci -> nazwana kość-dziecko (do kierunku)
for b in arm.data.bones:
    if b.name in KIERUNKI:
        nazwane = [c for c in b.children if c.name in KIERUNKI or c.name.endswith(("Head", "Hand", "Foot"))]
        cel_dz = KIERUNKI[b.name][1]
        dz = next((c for c in b.children if c.name == cel_dz), nazwane[0] if nazwane else None)
        if dz is not None:
            dziecko[b.name] = dz.name
        elif not b.children:
            dziecko[b.name] = None                    # ostatnia kość łańcucha (czubek palca) – kierunek z jej własnego ogona
kolejnosc = [b.name for b in arm.data.bones if b.name in dziecko]   # bones są w kolejności rodzic -> dziecko
for p in pb:
    p.rotation_mode = "QUATERNION"
for m in siatki:                                     # bez deformacji siatki przy liczeniu – dużo szybciej
    for mod in m.modifiers:
        if mod.type == "ARMATURE":
            mod.show_viewport = False


def baza(gora_v, bok_v):
    z = gora_v.normalized()
    x = (bok_v - z * bok_v.dot(z)).normalized()
    return Matrix((x, z.cross(x), z)).transposed()


rest_hips = MW @ arm.data.bones["Hips"].matrix_local
rest_baza = baza(glowa(arm.data.bones["Spine1"]) - glowa(arm.data.bones["Hips"]),
                 glowa(arm.data.bones["LeftLeg"]) - glowa(arm.data.bones["RightLeg"]))
wys_bioder = glowa(arm.data.bones["Hips"]).z
sc = bpy.context.scene
raport = {"id": ident, "mapowanie_kosci": mapa, "ruchy": []}
akcje = []
for plik in args.ruchy:
    nazwa = Path(plik).stem
    przed = set(bpy.data.objects)
    bpy.ops.import_anim.bvh(filepath=plik, global_scale=0.01, update_scene_fps=True, update_scene_duration=True)
    zr = next(o for o in bpy.data.objects if o not in przed)
    zmw = zr.matrix_world
    skala = wys_bioder / (zmw @ zr.data.bones["Hips"].head_local).z
    f0, f1 = (int(v) for v in zr.animation_data.action.frame_range)
    arm.animation_data_create()
    arm.animation_data.action = None
    poprz = {}                                         # kwaternion kości z poprzedniej klatki (ciągłość znaku, 28.11.2026)
    for f in range(f0, f1 + 1):
        sc.frame_set(f)
        P = {p.name: zmw @ p.head for p in zr.pose.bones}
        # każda klatka od pozy spoczynkowej (próba „skrętu od poprzedniej klatki” 28.11 dawała szybsze, nienaturalne obroty
        # przedramion – pomiar względem źródła BVH; wycofana)
        for nb in kolejnosc + ["Hips"]:
            pb[nb].rotation_quaternion = (1, 0, 0, 0)
        pb["Hips"].location = (0, 0, 0)
        bpy.context.view_layer.update()
        # biodra: orientacja z (góra, oś bioder) i położenie przeskalowane do postaci
        R = baza(P["Spine1"] - P["Hips"], P["LeftLeg"] - P["RightLeg"]) @ rest_baza.inverted()
        poz = Vector((P["Hips"].x * skala, P["Hips"].y * skala, P["Hips"].z * skala))
        if args.w_miejscu:                            # biodra zostają nad punktem startu, ruch tylko w pionie
            poz.x, poz.y = rest_hips.translation.x, rest_hips.translation.y
        M = Matrix.Translation(poz) @ R.to_4x4() @ Matrix.Translation(-rest_hips.translation) @ rest_hips
        pb["Hips"].matrix = MW.inverted() @ M
        bpy.context.view_layer.update()
        for nb in kolejnosc:
            src = KIERUNKI[nb]
            if src[0] not in P or src[1] not in P:
                continue
            g = MW @ pb[nb].head
            obecny = (MW @ pb[dziecko[nb]].head if dziecko[nb] else MW @ pb[nb].tail) - g
            q = obecny.rotation_difference(P[src[1]] - P[src[0]])
            Mw = MW @ pb[nb].matrix
            pb[nb].matrix = MW.inverted() @ (Matrix.Translation(g) @ q.to_matrix().to_4x4() @ Matrix.Translation(-g) @ Mw)
            bpy.context.view_layer.update()
        for nb in kolejnosc + ["Hips"]:
            q = pb[nb].rotation_quaternion.copy()
            if nb in poprz and poprz[nb].dot(q) < 0:          # ten sam obrót, przeciwny znak – bez obrotu „dookoła” przy interpolacji
                q.negate(); pb[nb].rotation_quaternion = q
            poprz[nb] = q
            pb[nb].keyframe_insert("rotation_quaternion", frame=f)
        pb["Hips"].keyframe_insert("location", frame=f)
    akcja = arm.animation_data.action
    akcja.name = nazwa
    akcja.use_fake_user = True
    akcje.append(akcja)
    raport["ruchy"].append({"nazwa": nazwa, "plik": str(plik), "klatki": f1 - f0 + 1, "fps": sc.render.fps})
    bpy.data.objects.remove(zr, do_unlink=True)
    print(f"RUCH: {nazwa} – {f1 - f0 + 1} klatek")
for m in siatki:
    for mod in m.modifiers:
        if mod.type == "ARMATURE":
            mod.show_viewport = True
for p in pb:
    p.rotation_quaternion = (1, 0, 0, 0)
    p.location = (0, 0, 0)

# ---------- 3. zapis ----------
arm.animation_data.action = akcje[0]
for o in bpy.data.objects:
    o.select_set(o is arm or o in siatki)
bpy.ops.export_scene.gltf(filepath=str(cel / f"{ident}.glb"), export_format="GLB", use_selection=True,
                          export_animations=True, export_animation_mode="ACTIONS")
pliki = {"glb": f"{ident}.glb"}
if args.fbx:
    bpy.ops.export_scene.fbx(filepath=str(cel / f"{ident}.fbx"), use_selection=True, apply_unit_scale=True,
                             apply_scale_options="FBX_SCALE_UNITS", path_mode="COPY", embed_textures=True,
                             axis_forward="-Y", axis_up="Z", bake_anim=True, bake_anim_use_all_actions=True,
                             bake_anim_use_nla_strips=False)
    pliki["fbx"] = f"{ident}.fbx"
raport["pliki"] = {k: {"plik": v, "mb": round((cel / v).stat().st_size / 1e6, 1)} for k, v in pliki.items()}
raport["w_miejscu"] = args.w_miejscu
# scena podglądu: kopia postaci na każdy ruch, w rzędzie
szer = max(m.dimensions.x for m in siatki) + 0.5
for i, akcja in enumerate(akcje):
    if i == 0:
        a2, m2 = arm, siatki
    else:
        a2 = arm.copy()
        a2.animation_data_create()
        sc.collection.objects.link(a2)
        m2 = []
        for m in siatki:
            k = m.copy()
            k.parent = a2
            for mod in k.modifiers:
                if mod.type == "ARMATURE":
                    mod.object = a2
            sc.collection.objects.link(k)
            m2.append(k)
    a2.location.x = arm.location.x + i * szer
    a2.animation_data.action = akcja
    if hasattr(a2.animation_data, "action_slot") and a2.animation_data.action_slot is None and len(akcja.slots):
        a2.animation_data.action_slot = akcja.slots[0]
    tekst = bpy.data.objects.new(f"etykieta_{akcja.name}", bpy.data.curves.new(akcja.name, "FONT"))
    tekst.data.body = akcja.name
    tekst.data.size = 0.15
    tekst.location = (a2.location.x - 0.3, 0.4, 0.02)
    sc.collection.objects.link(tekst)
sc.frame_start, sc.frame_end = 1, max(int(a.frame_range[1]) for a in akcje)
bpy.context.preferences.filepaths.save_version = 0      # bez kopii .blend1 w folderze wyników
bpy.ops.wm.save_as_mainfile(filepath=str(cel / "podglad_ruchow.blend"))
(cel / "raport.json").write_text(json.dumps(raport, indent=2, ensure_ascii=False))
print("@@ " + json.dumps(raport, ensure_ascii=False))
