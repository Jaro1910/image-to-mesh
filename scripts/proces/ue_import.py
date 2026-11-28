"""Unreal (commandlet): import FBX do projektu z materiałem MI_<ID> (rodzic: zmienna MASTER, domyślnie /Game/Materialy/M_Pipeline: BC -> Base Color,
ORM: R -> AO, G -> Roughness, B -> Metallic). Pliki źródłowe bez zmian. Używany do importu do gry i do testu.
Zmienne: PARTIA (lista FBX), WYNIK (.jsonl), BAZA (folder, względem którego liczona ścieżka w projekcie),
CEL (prefiks w projekcie, np. /Game/Assety albo /Game/Test), BEZ_MATERIALOW (kategorie oddzielone spacją, domyślnie moduly_budowlane),
DOMYSLNA_ORM (PNG neutralnej ORM dla mastera). Wznawialny: FBX z wpisem ok w WYNIK pomijany (WZNOW=1).
Do WYNIK: id, klasa, sloty, BC, ORM, ok; dla SK: kosc0, kosci, bone_N, kz (Root/Hips/Head/LeftToeBase w cm); pudło: min/max (SM) albo srodek/pol (SK)."""
import json
import os

import unreal

PARTIA, WY = os.environ["PARTIA"], os.environ["WYNIK"]; BAZA = os.environ["BAZA"]; CEL = os.environ.get("CEL", "/Game/Assety")
BEZ_MAT = set(os.environ.get("BEZ_MATERIALOW", "moduly_budowlane").split()); DOM_ORM = os.environ["DOMYSLNA_ORM"]
narz = unreal.AssetToolsHelpers.get_asset_tools(); MEL = unreal.MaterialEditingLibrary; EAL = unreal.EditorAssetLibrary


def importuj(plik, cel, opcje=None):
    t = unreal.AssetImportTask(); t.filename = plik; t.destination_path = cel; t.automated = True; t.save = True; t.replace_existing = True
    if opcje is not None:
        t.options = opcje
    narz.import_asset_tasks([t])
    return [unreal.load_asset(p) for p in t.get_editor_property("imported_object_paths")]


def tekstura(png, cel, liniowa):
    t = importuj(png, cel)[0]
    if liniowa:
        t.set_editor_property("srgb", False); t.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_MASKS)
        EAL.save_asset(t.get_path_name())
    return t


def master():
    s = os.environ.get("MASTER") or "/Game/Materialy/M_Pipeline"
    if EAL.does_asset_exist(s):
        return unreal.load_asset(s)
    orm_dom = tekstura(DOM_ORM, "/Game/Materialy", True)
    m = narz.create_asset(s.rsplit("/", 1)[1], s.rsplit("/", 1)[0], unreal.Material, unreal.MaterialFactoryNew())
    bc = MEL.create_material_expression(m, unreal.MaterialExpressionTextureSampleParameter2D, -500, -100)
    bc.set_editor_property("parameter_name", "BC"); bc.set_editor_property("sampler_type", unreal.MaterialSamplerType.SAMPLERTYPE_COLOR)
    bc.set_editor_property("texture", unreal.load_asset("/Engine/EngineResources/DefaultTexture"))
    orm = MEL.create_material_expression(m, unreal.MaterialExpressionTextureSampleParameter2D, -500, 250)
    orm.set_editor_property("parameter_name", "ORM"); orm.set_editor_property("sampler_type", unreal.MaterialSamplerType.SAMPLERTYPE_MASKS)
    orm.set_editor_property("texture", orm_dom)
    MEL.connect_material_property(bc, "RGB", unreal.MaterialProperty.MP_BASE_COLOR)
    MEL.connect_material_property(orm, "R", unreal.MaterialProperty.MP_AMBIENT_OCCLUSION)
    MEL.connect_material_property(orm, "G", unreal.MaterialProperty.MP_ROUGHNESS)
    MEL.connect_material_property(orm, "B", unreal.MaterialProperty.MP_METALLIC)
    m.set_editor_property("used_with_skeletal_mesh", True); MEL.recompile_material(m); EAL.save_asset(s)
    return m


def wek(v):
    return [round(v.x, 3), round(v.y, 3), round(v.z, 3)]


gotowe = set()
if os.environ.get("WZNOW") and os.path.exists(WY):
    for l in open(WY):
        try:
            d = json.loads(l)
        except ValueError:
            continue
        if d.get("ok"):
            gotowe.add(d["fbx"])
M = master()
for fbx in [l.strip() for l in open(PARTIA) if l.strip()]:
    if fbx in gotowe:
        continue
    d = os.path.dirname(fbx); wzgl = os.path.relpath(d, BAZA); kat = wzgl.split("/")[0] if "/" in wzgl else ""; ID = os.path.basename(d)
    cel = (CEL + "/" + wzgl.replace(" ", "_")).rstrip("/"); sk = os.path.basename(fbx).startswith("SK_")
    r = {"fbx": fbx, "id": ID, "kategoria": kat, "cel": cel, "ok": False}
    try:
        op = unreal.FbxImportUI(); op.import_mesh = True; op.import_as_skeletal = sk; op.import_animations = False
        op.import_materials = False; op.import_textures = False
        op.mesh_type_to_import = unreal.FBXImportType.FBXIT_SKELETAL_MESH if sk else unreal.FBXImportType.FBXIT_STATIC_MESH
        siatka = next(x for x in importuj(fbx, cel, op) if isinstance(x, (unreal.StaticMesh, unreal.SkeletalMesh)))
        r["klasa"] = type(siatka).__name__
        if sk:
            b = siatka.get_bounds(); r.update(srodek=wek(b.origin), pol=wek(b.box_extent))
            poza = unreal.AnimPoseExtensions.get_reference_pose(siatka.skeleton); nz = [str(x) for x in unreal.AnimPoseExtensions.get_bone_names(poza)]
            r.update(kosc0=nz[0] if nz else None, kosci=len(nz), bone_N=[x for x in nz if x.startswith("bone_")],
                     kz={x: wek(unreal.AnimPoseExtensions.get_bone_pose(poza, x, unreal.AnimPoseSpaces.WORLD).translation) for x in ("Root", "Hips", "Head", "LeftToeBase") if x in nz})
        else:
            b = siatka.get_bounding_box(); r.update(min=wek(b.min), max=wek(b.max))
        if kat in BEZ_MAT:
            r["material"] = "brak (kategoria bez materiałów)"; r["ok"] = True
        else:
            bc = tekstura(f"{d}/T_{ID}_BC.png", cel, False); orm = tekstura(f"{d}/T_{ID}_ORM.png", cel, True)
            if EAL.does_asset_exist(f"{cel}/MI_{ID}"):
                EAL.delete_asset(f"{cel}/MI_{ID}")
            mi = narz.create_asset(f"MI_{ID}", cel, unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
            MEL.set_material_instance_parent(mi, M); MEL.set_material_instance_texture_parameter_value(mi, "BC", bc)
            MEL.set_material_instance_texture_parameter_value(mi, "ORM", orm); EAL.save_asset(mi.get_path_name())
            if sk:
                sloty = list(siatka.get_editor_property("materials"))
                for s_ in sloty:
                    s_.set_editor_property("material_interface", mi)
                siatka.set_editor_property("materials", sloty); po = [s_.get_editor_property("material_interface") for s_ in siatka.get_editor_property("materials")]
            else:
                for n in range(len(siatka.get_editor_property("static_materials"))):
                    siatka.set_material(n, mi)
                po = [s_.get_editor_property("material_interface") for s_ in siatka.get_editor_property("static_materials")]
            EAL.save_asset(siatka.get_path_name())
            tbc = MEL.get_material_instance_texture_parameter_value(mi, "BC")
            r.update(material=mi.get_name(), sloty=[p.get_name() if p else None for p in po], BC=[tbc.get_name(), tbc.blueprint_get_size_x(), tbc.blueprint_get_size_y()],
                     ORM=[orm.get_name(), orm.blueprint_get_size_x(), orm.get_editor_property("srgb")])
            r["ok"] = all(p is not None and p.get_name() == mi.get_name() for p in po) and tbc.get_name() == bc.get_name() and tbc.blueprint_get_size_x() > 0
    except Exception as e:  # noqa: BLE001
        r["BLAD"] = str(e)[:400]
    with open(WY, "a") as f:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")
