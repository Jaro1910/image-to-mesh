"""Test eksportu pod Unreal bez Unreala (autor 27.11.2026): czy FBX z karty Eksport jest gotowy do importu. Blender w tle.

    blender -b --factory-startup --python test_fbx.py -- <katalog_eksportu_ID> [<katalog> ...]

Na każdy katalog 07_eksport/<ID>/ (SM_/SK_<ID>.fbx, T_<ID>_*.png, raport.json):
  plik        FBX wczytuje się w Blenderze; nagłówek: UnitScaleFactor (Blender w metrach zapisuje 100 – Unreal przelicza go sam; o skali
              decyduje test wymiarów po wczytaniu), osie UpAxis / FrontAxis
  wymiary     po wczytaniu = wymiary z raportu eksportu (±2 %) – skala i osie bez przekłamań
  podstawa    najniższy punkt na z = 0 (±1 cm), gdy origin = podstawa_srodek
  tekstury    każdy materiał FBX ma podpiętą teksturę koloru o nazwie T_<ID>…_BC.png (nie Image_0 – błąd starego eksportu) i ten plik
              leży obok FBX; T_<ID>_ORM.png istnieje; tekstury w potędze dwójki. Brak odwołania (np. „Image_0”) = UWAGA, nie błąd:
              Unreal zaimportuje siatkę bez tekstury, materiał MI_<ID> trzeba podpiąć skryptem (tak działa import z karty 7)
  siatka      trójkąty = raport; brak pustych siatek
  szkielet    (SK_) armatura, korzeń „Root”, liczba kości = raport, bez kości liściowych (*_end), każda siatka z modyfikatorem Armature,
              wierzchołki bez wag (udział)
Błąd = asset niegotowy do Unreala; uwaga = do decyzji autora. Wynik: <katalog>/test_fbx.json + linia „@@ {json}” na katalog.
"""
import json
import sys
from pathlib import Path

import bpy
import mathutils

KATALOGI = [Path(p) for p in sys.argv[sys.argv.index("--") + 1:]]


def naglowek(plik: Path) -> dict:
    """GlobalSettings i nazwy plików tekstur z FBX (parser dodatku FBX Blendera)."""
    from io_scene_fbx import parse_fbx
    root, _ = parse_fbx.parse(str(plik))
    wyn = {"tekstury_fbx": []}

    def wartosc(el):
        return el.props[-1] if el.props else None

    for el in root.elems:
        if el.id == b"GlobalSettings":
            for p70 in el.elems:
                if p70.id == b"Properties70":
                    for p in p70.elems:
                        n = p.props[0].decode(errors="replace") if p.props else ""
                        if n in ("UnitScaleFactor", "UpAxis", "UpAxisSign", "FrontAxis", "FrontAxisSign", "CoordAxis", "CoordAxisSign"):
                            wyn[n] = wartosc(p)
        if el.id == b"Objects":
            for ob in el.elems:
                if ob.id in (b"Texture", b"Video"):
                    for s in ob.elems:
                        if s.id in (b"RelativeFilename", b"FileName") and s.props:
                            v = s.props[0].decode(errors="replace") if isinstance(s.props[0], bytes) else str(s.props[0])
                            if v:
                                wyn["tekstury_fbx"].append(Path(v.replace("\\", "/")).name)
    wyn["tekstury_fbx"] = sorted(set(wyn["tekstury_fbx"]))
    return wyn


def potega2(n):
    return n > 0 and (n & (n - 1)) == 0


for K in KATALOGI:
    bledy, uwagi, info = [], [], {}
    rap = json.loads((K / "raport.json").read_text()) if (K / "raport.json").exists() else {}
    ID = K.name
    fbx = next(iter(sorted(K.glob("S[MK]_*.fbx"))), None)
    if fbx is None:
        bledy.append("brak pliku SM_/SK_*.fbx")
    else:
        info["plik"] = fbx.name; sk = fbx.name.startswith("SK_")
        try:
            info.update(naglowek(fbx))
        except Exception as e:  # noqa: BLE001
            uwagi.append(f"nagłówek FBX nieczytelny: {e}")
        if info.get("UnitScaleFactor") is not None and float(info["UnitScaleFactor"]) not in (1.0, 100.0):
            uwagi.append(f"nietypowy UnitScaleFactor {info['UnitScaleFactor']} (1 = cm, 100 = m)")
        if info.get("UpAxis") is not None and int(info["UpAxis"]) != 2:
            uwagi.append(f"UpAxis {info['UpAxis']} (Z-up = 2)")
        bpy.ops.wm.read_factory_settings(use_empty=True)
        try:
            bpy.ops.import_scene.fbx(filepath=str(fbx))
        except Exception as e:  # noqa: BLE001
            bledy.append(f"FBX nie wczytuje się: {e}")
        siatki = [o for o in bpy.data.objects if o.type == "MESH"]
        arm = next((o for o in bpy.data.objects if o.type == "ARMATURE"), None)
        if not siatki:
            bledy.append("brak siatki w FBX")
        else:
            bpy.context.view_layer.update()
            pts = [o.matrix_world @ mathutils.Vector(c) for o in siatki for c in o.bound_box]
            mn = [min(p[i] for p in pts) for i in range(3)]; mx = [max(p[i] for p in pts) for i in range(3)]
            wym = [round(mx[i] - mn[i], 3) for i in range(3)]; info["wymiary_m"] = wym; info["wymiary_cm_unreal"] = [round(v * 100, 1) for v in wym]
            info["min_z_m"] = round(mn[2], 4)
            if rap.get("wymiary_m"):
                if any(abs(a - b) > 0.02 * max(b, 0.01) for a, b in zip(wym, rap["wymiary_m"])):
                    bledy.append(f"wymiary po wczytaniu {wym} m ≠ raport {rap['wymiary_m']} m (skala albo osie)")
            if (rap.get("origin") or "podstawa_srodek") == "podstawa_srodek" and abs(mn[2]) > 0.01:
                uwagi.append(f"najniższy punkt z = {mn[2] * 100:.1f} cm (oczekiwane 0)")
            tri = sum(len(p.vertices) - 2 for o in siatki for p in o.data.polygons); info["trojkaty"] = tri
            if rap.get("trojkaty") and abs(tri - rap["trojkaty"]) > 0.01 * rap["trojkaty"]:
                uwagi.append(f"trójkąty {tri} ≠ raport {rap['trojkaty']}")
            # materiały i tekstury
            mats = {m for o in siatki for m in o.data.materials if m}
            info["materialy"] = sorted(m.name for m in mats)
            if not mats:
                bledy.append("siatka bez materiału")
            for m in mats:
                obr = [n.image for n in (m.node_tree.nodes if m.use_nodes else []) if n.type == "TEX_IMAGE" and n.image]
                nazwy = [Path(bpy.path.abspath(i.filepath) or i.name).name for i in obr]
                bc = [n for n in nazwy if n.startswith(f"T_{ID}") and n.endswith("_BC.png")]
                if not bc:
                    uwagi.append(f"materiał {m.name}: FBX nie wskazuje T_{ID}_BC.png (w FBX: {', '.join(nazwy) or 'nic'}) – w Unrealu tekstura do podpięcia materiałem MI_{ID}")
                for n in bc:
                    if not (K / n).exists():
                        bledy.append(f"tekstura {n} podpięta w FBX, ale nie ma pliku obok FBX")
        for t in ("BC", "ORM"):
            p = K / f"T_{ID}_{t}.png"
            if not p.exists() and not list(K.glob(f"T_{ID}*_{t}.png")):
                bledy.append(f"brak pliku T_{ID}_{t}.png")
        for p in sorted(K.glob(f"T_{ID}*.png")):
            im = bpy.data.images.load(str(p)); w, h = im.size
            if not (potega2(w) and potega2(h)):
                uwagi.append(f"{p.name}: {w}×{h} – nie potęga dwójki (Unreal bez mipmap)")
            bpy.data.images.remove(im)
        # szkielet
        if sk:
            if arm is None:
                bledy.append("SK_ bez armatury")
            else:
                kosci = arm.data.bones; korzen = [b.name for b in kosci if b.parent is None]
                info.update(kosci=len(kosci), korzen=korzen)
                if korzen != ["Root"]:
                    bledy.append(f"korzeń szkieletu {korzen} (oczekiwany jeden: Root)")
                if rap.get("kosci") and len(kosci) != rap["kosci"]:
                    uwagi.append(f"kości {len(kosci)} ≠ raport {rap['kosci']}")
                liscie = [b.name for b in kosci if b.name.endswith("_end")]
                if liscie:
                    uwagi.append(f"kości liściowe: {len(liscie)}")
                for o in siatki:
                    if not any(md.type == "ARMATURE" and md.object == arm for md in o.modifiers):
                        bledy.append(f"siatka {o.name} niepodpięta pod szkielet")
                    gr = {g.index for g in o.vertex_groups}
                    bez = sum(1 for v in o.data.vertices if not any(g.group in gr and g.weight > 0 for g in v.groups))
                    if bez:
                        (bledy if bez > 0.01 * len(o.data.vertices) else uwagi).append(f"{o.name}: {bez} wierzchołków bez wag ({100 * bez / len(o.data.vertices):.1f} %)")
    wynik = {"id": ID, "ok": not bledy, "bledy": bledy, "uwagi": uwagi, **info}
    (K / "test_fbx.json").write_text(json.dumps(wynik, ensure_ascii=False, indent=1))
    print("@@ " + json.dumps(wynik, ensure_ascii=False), flush=True)
print("KONIEC_TESTU_FBX", flush=True)
