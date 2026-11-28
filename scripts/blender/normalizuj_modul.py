"""Normalizacja modułu budowlanego (kategoria `module`) po clean: orientacja osi, pomiar, przycięcie boków na płasko,
skala nierównomierna do wymiaru docelowego, pivot. Wymiary, boki do cięcia i progi: configs/moduly.json.

    blender --background --factory-startup --python normalizuj_modul.py -- --wejscie <clean>.glb --wyjscie <katalog> \
        --id <id pliku> --modul TM-01 [--konfig configs/moduly.json] [--format glb fbx]

Konwencja osi (Blender, Z w górę, jak po clean): X szerokość, Y grubość/głębokość, Z wysokość; obraz A (lewy widok
arkusza) patrzy w -Y. Połać leży płasko (długość wzdłuż skosu w osi Y) – nachylenie nadaje dopiero scena.
Kolejność: orientacja -> pomiar (odchylenie proporcji) -> cięcie boków płaszczyzną z zamknięciem przekroju (góra i dół
nietknięte) -> skala nierównomierna, po której przycięte osie mają dokładnie wymiar docelowy -> pivot.
Wynik: <katalog>/<id>.glb (.fbx), raport_normalizacji.json; na stdout linia „@@ {raport}”.
"""
import argparse
import json
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
p = argparse.ArgumentParser()
p.add_argument("--wejscie", required=True)
p.add_argument("--wyjscie", required=True)
p.add_argument("--id", required=True)
p.add_argument("--modul", required=True, help="ID modułu z configs/moduly.json, np. TM-01")
p.add_argument("--konfig", default=str(Path(__file__).resolve().parents[2] / "configs/moduly.json"))
p.add_argument("--format", nargs="+", choices=["glb", "fbx"], default=["glb"])
a = p.parse_args(argv)

konf = json.loads(Path(a.konfig).read_text())
par = konf["normalizacja"]
m = konf["moduly"].get(a.modul)
if m is None:
    sys.exit(f"brak modułu {a.modul} w {a.konfig}")
CEL = [v / 100 for v in m["wymiar_cm"]]
OSIE = "xyz"

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=a.wejscie)
siatki = [o for o in bpy.data.objects if o.type == "MESH"]
if not siatki:
    sys.exit("w pliku nie ma siatki")
for o in list(bpy.data.objects):
    if o.type != "MESH":
        bpy.data.objects.remove(o, do_unlink=True)
bpy.ops.object.select_all(action="DESELECT")
for o in siatki:
    o.select_set(True)
bpy.context.view_layer.objects.active = siatki[0]
if len(siatki) > 1:
    bpy.ops.object.join()
obj = bpy.context.view_layer.objects.active
obj.name = a.id
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

bm = bmesh.new()
bm.from_mesh(obj.data)
bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)   # import GLB rozcina wierzchołki na szwach UV – bez tego każda krawędź „otwarta”


def bbox():
    mn = Vector((min(v.co[i] for v in bm.verts) for i in range(3)))
    mx = Vector((max(v.co[i] for v in bm.verts) for i in range(3)))
    return mn, mx


def odchylenia(d):
    """Odchylenie proporcji każdej osi (%) względem skali wspólnej (mediana skal osi)."""
    s = [CEL[i] / d[i] for i in range(3)]
    sr = sorted(s)[1]
    return [round(100 * (x / sr - 1), 1) for x in s]


def ocena(d):
    """Dopasowanie orientacji: suma |log| ilorazów skal osi do skali wspólnej – zawyżenie i zaniżenie ważą tyle samo."""
    import math
    s = [CEL[i] / max(d[i], 1e-9) for i in range(3)]
    sr = sorted(s)[1]
    return sum(abs(math.log(x / sr)) for x in s)


def przeksztalc(mat):
    bmesh.ops.transform(bm, matrix=mat, verts=bm.verts)
    if mat.determinant() < 0:
        bmesh.ops.reverse_faces(bm, faces=bm.faces)


# ---------- 1. orientacja ----------
mn, mx = bbox()
d0 = mx - mn
kandydaci = []
if m.get("obroty", "pion") == "pion":
    kandydaci = [Matrix.Identity(3), Matrix.Rotation(1.5707963267948966, 3, "Z")]
else:
    import itertools
    for perm in itertools.permutations(range(3)):
        r = Matrix([[1.0 if perm[w] == k else 0.0 for k in range(3)] for w in range(3)])
        if r.determinant() < 0:
            r[0] = -r[0]                                # obrót właściwy, bez lustra
        kandydaci.append(r)
obrot = min(kandydaci, key=lambda r: ocena([abs(x) for x in (r @ d0)]))
przeksztalc(obrot.to_4x4())


def przekroj(os_, strona, mn, mx, pas):
    """Szerokość przekroju (po drugiej osi poziomej) w pasie przy stronie min/max osi."""
    druga = 1 - os_
    d = mx[os_] - mn[os_]
    if strona == "min":
        w = [v.co[druga] for v in bm.verts if v.co[os_] <= mn[os_] + pas * d]
    else:
        w = [v.co[druga] for v in bm.verts if v.co[os_] >= mx[os_] - pas * d]
    return (max(w) - min(w)) if w else 0.0


# narożnik: wolne końce ramion na +X i +Y (styk ścian z wystającymi balami przy min X / min Y)
przytnij = m.get("przytnij", {})
if any(v == "wolny_koniec" for v in przytnij.values()):
    najlepszy = None
    for k in range(4):
        r = Matrix.Rotation(k * 1.5707963267948966, 4, "Z")
        przeksztalc(r)
        mn, mx = bbox()
        pas = par["pas_wolnego_konca_proc"] / 100       # szerszy niż wystające końce bali przy styku ramion
        wynik = sum(przekroj(o, "max", mn, mx, pas) - przekroj(o, "min", mn, mx, pas)
                    for o, nazwa in ((0, "x"), (1, "y")) if przytnij.get(nazwa) == "wolny_koniec")
        if najlepszy is None or wynik < najlepszy[0]:
            najlepszy = (wynik, k)
        przeksztalc(r.inverted())
    przeksztalc(Matrix.Rotation(najlepszy[1] * 1.5707963267948966, 4, "Z"))
    obrot = Matrix.Rotation(najlepszy[1] * 1.5707963267948966, 3, "Z") @ obrot

# ręcznie: wierzch modułu był na dole (np. połać krokwiami do góry) – obrót o 180° wokół X
if m.get("odwroc"):
    przeksztalc(Matrix.Rotation(3.141592653589793, 4, "X"))
    obrot = Matrix.Rotation(3.141592653589793, 3, "X") @ obrot

# obrót o 180° w płaszczyźnie ściany (wokół Y): np. skos MG-W06 z bryły odwróconego skosu MG-W08 – lico zostaje w -Y
if m.get("obrot_y_180"):
    przeksztalc(Matrix.Rotation(3.141592653589793, 4, "Y"))
    obrot = Matrix.Rotation(3.141592653589793, 3, "Y") @ obrot

# płyta (podłoga z legarami): płaska strona na wierzch – w komórkach 5 cm wysokość wierzchu (max z) ma mały rozrzut po
# stronie desek, duży po stronie legarów; to samo dla spodu (min z)
if m.get("wierzch_plaski"):
    import statistics
    gora, dol = {}, {}
    for v in bm.verts:
        k = (int(v.co.x // 0.05), int(v.co.y // 0.05))
        gora[k] = max(gora.get(k, v.co.z), v.co.z)
        dol[k] = min(dol.get(k, v.co.z), v.co.z)
    if statistics.pstdev(gora.values()) > statistics.pstdev(dol.values()):
        przeksztalc(Matrix.Rotation(3.141592653589793, 4, "X"))
        obrot = Matrix.Rotation(3.141592653589793, 3, "X") @ obrot

# narożnik dachu: najwyższy punkt w rogu max X / max Y (okapy wzdłuż min X i min Y) – obrót wokół Z co 90°
if m.get("szczyt_przy") == "max_xy":
    for k in range(4):
        mn, mx = bbox()
        sr = (mn + mx) / 2
        szczyt = max(bm.verts, key=lambda v: v.co.z).co
        if szczyt.x >= sr.x and szczyt.y >= sr.y:
            break
        przeksztalc(Matrix.Rotation(1.5707963267948966, 4, "Z"))
        obrot = Matrix.Rotation(1.5707963267948966, 3, "Z") @ obrot

# klin / skos: pionowy bok (krawędź na pełną wysokość) po stronie `pion_przy` (min_x / max_x), inaczej odbicie w X
# – lustrzana para (np. MG-W06 / MG-W07) to ta sama bryła z przeciwnym `pion_przy`
lustro = False
if m.get("pion_przy") in ("min_x", "max_x"):
    mn, mx = bbox()
    d = mx.x - mn.x

    def zakres_z(przy_min):
        z = [v.co.z for v in bm.verts if (v.co.x <= mn.x + 0.1 * d if przy_min else v.co.x >= mx.x - 0.1 * d)]
        return (max(z) - min(z)) if z else 0
    pion_min = zakres_z(True) >= zakres_z(False)
    if pion_min != (m["pion_przy"] == "min_x"):
        przeksztalc(Matrix.Scale(-1, 4, Vector((1, 0, 0))))
        lustro = True

# ---------- 1b. wyprostowanie (płaska warstwa wygięta przez TRELLIS): od Z odjęta wygładzona wysokość środka warstwy ----------
# siatka 5 cm, środek = (min + max) / 2 w komórce, wygładzenie 3 × 3, próbkowanie dwuliniowe – lokalna grubość i detal zostają
if m.get("wyprostuj"):
    import numpy as np
    G = 0.05
    xyz = np.array([v.co[:] for v in bm.verts])
    x0, y0 = xyz[:, 0].min(), xyz[:, 1].min()
    ix, iy = ((xyz[:, 0] - x0) / G).astype(int), ((xyz[:, 1] - y0) / G).astype(int)
    nx, ny = ix.max() + 1, iy.max() + 1
    lo, hi = np.full((nx, ny), np.inf), np.full((nx, ny), -np.inf)
    np.minimum.at(lo, (ix, iy), xyz[:, 2])
    np.maximum.at(hi, (ix, iy), xyz[:, 2])
    pelne = np.isfinite(lo)
    srodek = np.where(pelne, (lo + hi) / 2, 0.0)
    wagi = pelne.astype(float)
    for _ in range(3):                                   # dziury i brzegi: wartość z sąsiadów, potem wygładzenie
        s = np.pad(srodek * wagi, 1)
        w = np.pad(wagi, 1)
        suma = sum(s[1 + dx:nx + 1 + dx, 1 + dy:ny + 1 + dy] for dx in (-1, 0, 1) for dy in (-1, 0, 1))
        licz = sum(w[1 + dx:nx + 1 + dx, 1 + dy:ny + 1 + dy] for dx in (-1, 0, 1) for dy in (-1, 0, 1))
        srodek = np.where(licz > 0, suma / np.maximum(licz, 1e-9), 0.0)
        wagi = (licz > 0).astype(float)
    fx = np.clip((xyz[:, 0] - x0) / G - 0.5, 0, nx - 1)
    fy = np.clip((xyz[:, 1] - y0) / G - 0.5, 0, ny - 1)
    i0, j0 = np.minimum(fx.astype(int), nx - 2).clip(0), np.minimum(fy.astype(int), ny - 2).clip(0)
    tx, ty = fx - i0, fy - j0
    i1, j1 = np.minimum(i0 + 1, nx - 1), np.minimum(j0 + 1, ny - 1)
    z_sr = (srodek[i0, j0] * (1 - tx) * (1 - ty) + srodek[i1, j0] * tx * (1 - ty)
            + srodek[i0, j1] * (1 - tx) * ty + srodek[i1, j1] * tx * ty)
    for v, dz in zip(bm.verts, z_sr):
        v.co.z -= dz
    # odstające źdźbła (pojedyncze kolce wysoko nad / pod warstwą) zawyżają wymiar Z i spłaszczają resztę przy skalowaniu
    odl = np.abs(np.array([v.co.z for v in bm.verts]))
    prog = 1.5 * np.percentile(odl, 95)
    bmesh.ops.delete(bm, geom=[v for v, d in zip(list(bm.verts), odl) if d > prog], context="VERTS")

# ---------- 2. pomiar ----------
mn, mx = bbox()
d_przed = mx - mn
odch = odchylenia(d_przed)
krawedzie_otwarte_przed = sum(1 for e in bm.edges if len(e.link_faces) != 2)

# ---------- 3. przycięcie boków na płasko (góra i dół nigdy) ----------
ciecia = []
for nazwa, tryb in przytnij.items():
    os_ = OSIE.index(nazwa)
    if os_ == 2:
        continue
    strony = {"oba": ("min", "max"), "min": ("min",), "max": ("max",), "wolny_koniec": ("max",)}[tryb]
    for strona in strony:
        mn, mx = bbox()
        wglab = par["przyciecie_proc"] / 100 * (mx[os_] - mn[os_])
        n = Vector((0, 0, 0))
        n[os_] = 1 if strona == "max" else -1
        punkt = Vector((0, 0, 0))
        punkt[os_] = mx[os_] - wglab if strona == "max" else mn[os_] + wglab
        wynik = bmesh.ops.bisect_plane(bm, geom=bm.verts[:] + bm.edges[:] + bm.faces[:], dist=1e-5,
                                       plane_co=punkt, plane_no=n, clear_outer=True)
        na_plaszczyznie = {v for v in wynik["geom_cut"] if isinstance(v, bmesh.types.BMVert)}
        brzeg = [e for e in bm.edges if len(e.link_faces) == 1 and all(v in na_plaszczyznie for v in e.verts)]
        nowe = bmesh.ops.holes_fill(bm, edges=brzeg, sides=0)["faces"] if brzeg else []
        ciecia.append({"os": nazwa, "strona": strona, "wglab_mm": round(wglab * 1000, 1), "zamkniete_sciany": len(nowe)})

# ---------- 4. skala nierównomierna do wymiaru docelowego ----------
mn, mx = bbox()
d_ciete = mx - mn
skala = [CEL[i] / d_ciete[i] for i in range(3)]
if m.get("skala_z") == "jak_x":                     # warstwa bez ściskania: grubość w proporcji jak szerokość
    skala[2] = skala[0]
przeksztalc(Matrix.Diagonal((*skala, 1.0)))

# ---------- 4a. warstwy (np. strzecha): N kopii jedna na drugiej w Z, jedna siatka – grubość bez rozciągania ----------
# skok między warstwami = najcieńsze miejsce warstwy (10. percentyl grubości w komórkach 5 cm), żeby kolejna warstwa
# wchodziła w poprzednią i nigdzie nie zostawała szczelina
krok_warstwy = None
if m.get("warstwy", 1) > 1:
    komorki = {}
    for v in bm.verts:
        k = (int(v.co.x // 0.05), int(v.co.y // 0.05))
        lo, hi = komorki.get(k, (v.co.z, v.co.z))
        komorki[k] = (min(lo, v.co.z), max(hi, v.co.z))
    grubosci = sorted(hi - lo for lo, hi in komorki.values())
    krok_warstwy = m["warstwy_skok_cm"] / 100 if m.get("warstwy_skok_cm") else grubosci[len(grubosci) // 10]
    oryginal = bm.verts[:] + bm.edges[:] + bm.faces[:]
    for k in range(1, m["warstwy"]):
        nowe = bmesh.ops.duplicate(bm, geom=oryginal)["geom"]
        bmesh.ops.translate(bm, vec=Vector((0, 0, k * krok_warstwy)),
                            verts=[v for v in nowe if isinstance(v, bmesh.types.BMVert)])

# ---------- 4b. pogrubienie (np. strzecha): górna połowa w górę, faktura wierzchu i spodu bez rozciągania ----------
if m.get("pogrubienie_cm"):
    mn, mx = bbox()
    srodek_z = (mn.z + mx.z) / 2
    for v in bm.verts:
        if v.co.z > srodek_z:
            v.co.z += m["pogrubienie_cm"] / 100

# ---------- 4c. okap (połać): postrzępiony koniec w Y przy min Y – inaczej obrót o 180° wokół Z ----------
# nierówność krawędzi = rozrzut skrajnego Y w pasach X co 5 cm; okap ma luźne źdźbła, brzeg przy kalenicy jest wiązany
if m.get("okap_przy") == "min_y":
    mn, mx = bbox()
    pasy_min, pasy_max = {}, {}
    for v in bm.verts:
        k = int((v.co.x - mn.x) // 0.05)
        pasy_min[k] = min(pasy_min.get(k, v.co.y), v.co.y)
        pasy_max[k] = max(pasy_max.get(k, v.co.y), v.co.y)

    def rozrzut(w):
        w = list(w)
        sr = sum(w) / len(w)
        return (sum((x - sr) ** 2 for x in w) / len(w)) ** 0.5
    if rozrzut(pasy_max.values()) > rozrzut(pasy_min.values()):
        sr = (mn + mx) / 2
        przeksztalc(Matrix.Translation(sr) @ Matrix.Rotation(3.141592653589793, 4, "Z") @ Matrix.Translation(-sr))
        obrot = Matrix.Rotation(3.141592653589793, 3, "Z") @ obrot

# ---------- 4d. zamknięty koniec (zwieńczenie otwarte z jednej strony): przy max Y – inaczej obrót o 180° wokół Z ----------
# zamknięty koniec ma ścianę szczytu: więcej wierzchołków w środkowym pasie X przy samym końcu Y niż koniec otwarty
if m.get("zamkniety_przy") == "max_y":
    mn, mx = bbox()
    sx, dy = (mn.x + mx.x) / 2, 0.08 * (mx.y - mn.y)
    pas = 0.3 * (mx.x - mn.x)
    przy_min = sum(1 for v in bm.verts if abs(v.co.x - sx) < pas and v.co.y < mn.y + dy)
    przy_max = sum(1 for v in bm.verts if abs(v.co.x - sx) < pas and v.co.y > mx.y - dy)
    if przy_min > przy_max:
        sr = (mn + mx) / 2
        przeksztalc(Matrix.Translation(sr) @ Matrix.Rotation(3.141592653589793, 4, "Z") @ Matrix.Translation(-sr))
        obrot = Matrix.Rotation(3.141592653589793, 3, "Z") @ obrot

# ---------- 5. pivot ----------
mn, mx = bbox()
przes = Vector([v / 100 for v in m.get("pivot_cm", [0, 0, 0])])
przeksztalc(Matrix.Translation(-(mn + przes)))
mn, mx = bbox()
d_po = mx - mn

krawedzie_otwarte = sum(1 for e in bm.edges if len(e.link_faces) != 2)
bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 3])
trojkaty = len(bm.faces)
bm.to_mesh(obj.data)
bm.free()
obj.data.update()

tol = par["tolerancja_mm"] / 1000
ciete_osie = sorted({c["os"] for c in ciecia})
raport = {
    "id": a.id, "modul": a.modul, "nazwa": m.get("nazwa"),
    "konwencja": "X szerokość, Y grubość, Z wysokość (Z w górę); obraz A patrzy w -Y; pivot = narożnik min X/Y/Z"
                 + (f" przesunięty o {m['pivot_cm']} cm" if m.get("pivot_cm") else ""),
    "obrot_osi": [[round(x, 3) for x in w] for w in obrot], "lustro_x": lustro,
    "wymiar_przed_cm": [round(v * 100, 1) for v in d_przed],
    "wymiar_po_cm": [round(v * 100, 2) for v in d_po],
    "wymiar_cel_cm": m["wymiar_cm"],
    "skala_osi": [round(s, 4) for s in skala],
    "odchylenie_proporcji_proc": dict(zip(OSIE, odch)),
    "ostrzezenie_proporcji": [o for o, v in zip(OSIE, odch) if abs(v) > par["prog_odchylenia_proc"]],
    "ciecia": ciecia,
    "warstwy": {"liczba": m["warstwy"], "skok_cm": round(krok_warstwy * 100, 2)} if krok_warstwy else None,
    "przyciete_osie_w_tolerancji": {o: abs(d_po[OSIE.index(o)] - CEL[OSIE.index(o)]) <= tol for o in ciete_osie},
    "trojkaty": trojkaty,
    "otwarte_krawedzie_przed": krawedzie_otwarte_przed, "otwarte_krawedzie_po": krawedzie_otwarte,
    "bryla_zamknieta": krawedzie_otwarte == 0,
    "pliki": {},
}

cel = Path(a.wyjscie)
cel.mkdir(parents=True, exist_ok=True)
bpy.ops.object.select_all(action="DESELECT")
obj.select_set(True)
if "glb" in a.format:
    bpy.ops.export_scene.gltf(filepath=str(cel / f"{a.id}.glb"), export_format="GLB", use_selection=True)
    raport["pliki"]["glb"] = f"{a.id}.glb"
if "fbx" in a.format:
    bpy.ops.export_scene.fbx(filepath=str(cel / f"{a.id}.fbx"), use_selection=True, apply_unit_scale=True,
                             apply_scale_options="FBX_SCALE_UNITS", path_mode="COPY", embed_textures=True,
                             axis_forward="-Y", axis_up="Z")
    raport["pliki"]["fbx"] = f"{a.id}.fbx"
(cel / "raport_normalizacji.json").write_text(json.dumps(raport, ensure_ascii=False, indent=1))
print("@@ " + json.dumps(raport, ensure_ascii=False))
