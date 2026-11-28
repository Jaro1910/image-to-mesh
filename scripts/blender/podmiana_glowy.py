"""Podmiana głowy postaci ludzkiej na głowę z osobnego przebiegu TRELLIS (krok `clean`, opcja „głowa”).

TRELLIS ma stałą rozdzielczość na cały obiekt, więc twarz postaci w całości jest rozmyta. Przebieg na samą głowę
(kadr z tego samego obrazu, scripts/trellis_partia.py) daje twarz kilka razy dokładniejszą – tu wstawiamy ją w postać:

1. dopasowanie siatki głowy do głowy postaci: zgrubnie po kadrze, potem ICP ze skalą (Umeyama),
2. szyja = najwęższe miejsce w przedziale 81,5–87% wzrostu (między barkami a podbródkiem),
3. z postaci znika wszystko nad szyją, z głowy wszystko poniżej szyi i kołnierza,
4. szew na granicy skóra–tkanina: w pasie pod szyją z postaci znika skóra (zostaje kołnierz), z głowy koszula
   (zostaje skóra); klasy trójkątów z koloru tekstury, wygładzone głosem większości sąsiadów,
5. drobne, odłączone kawałki przy szwie są usuwane; obie siatki łączone w jeden obiekt (dwa materiały).

Warunek: postać ma odsłoniętą szyję (Qwen: „her neck and throat clearly visible above the shirt collar”).
"""
import bmesh
import bpy
import numpy as np
from mathutils import Matrix
from mathutils.kdtree import KDTree

PAS_KOLNIERZA = 0.07          # m pod szyją: tu przebiega szew skóra–tkanina
ZAKLADKA = 0.004              # m zachodzenia siatek na cięciu


def _wczytaj_glowe(sciezka: str):
    przed = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=sciezka)
    nowe = [o for o in bpy.data.objects if o not in przed]
    siatki = [o for o in nowe if o.type == "MESH"]
    for o in siatki:
        m = o.matrix_world.copy(); o.parent = None; o.matrix_world = m
    for o in nowe:
        if o.type != "MESH":
            bpy.data.objects.remove(o, do_unlink=True)
    bpy.ops.object.select_all(action="DESELECT")
    for o in siatki:
        o.select_set(True)
    bpy.context.view_layer.objects.active = siatki[0]
    if len(siatki) > 1:
        bpy.ops.object.join()
    glowa = bpy.context.view_layer.objects.active
    glowa.data.transform(glowa.matrix_world); glowa.matrix_world = Matrix.Identity(4)
    return glowa


def _icp(cialo_pkt, glowa_pkt, udzial, Z1, Hc):
    """Głowa -> głowa postaci: skala s, obrót R, przesunięcie t (B ≈ s R A + t)."""
    strefa = cialo_pkt[cialo_pkt[:, 2] > Z1 - udzial * Hc]
    s = (udzial * Hc) / np.ptp(glowa_pkt[:, 2])
    t = np.array([strefa[:, 0].mean(), strefa[:, 1].mean(), Z1]) - s * np.array(
        [glowa_pkt[:, 0].mean(), glowa_pkt[:, 1].mean(), glowa_pkt[:, 2].max()])
    kd = KDTree(len(strefa))
    for i, p in enumerate(strefa):
        kd.insert(p, i)
    kd.balance()
    gora = glowa_pkt[glowa_pkt[:, 2] > glowa_pkt[:, 2].min() + 0.25 * np.ptp(glowa_pkt[:, 2])]   # bez uciętych ramion
    gora = gora[np.random.default_rng(0).choice(len(gora), min(6000, len(gora)), replace=False)]
    R = np.eye(3)
    for _ in range(40):
        X = (s * (R @ gora.T)).T + t
        Y = np.array([kd.find(p)[0] for p in X])
        d = np.linalg.norm(X - Y, axis=1)
        keep = d < max(np.percentile(d, 80), 0.003)
        A, B = gora[keep], Y[keep]
        ma, mb = A.mean(0), B.mean(0)
        A0, B0 = A - ma, B - mb
        U, D, Vt = np.linalg.svd(B0.T @ A0 / len(A))
        Sg = np.eye(3); Sg[2, 2] = np.sign(np.linalg.det(U @ Vt))
        R = U @ Sg @ Vt
        s = np.trace(np.diag(D) @ Sg) / (A0 ** 2).sum(1).mean()
        t = mb - s * R @ ma
    M = np.eye(4); M[:3, :3] = s * R; M[:3, 3] = t
    return Matrix(M.tolist()), float(d[keep].mean()), float(s)


def _szyja(glowa_pkt, Z0, Z1, Hc, udzial):
    najl = None
    for z in np.arange(max(Z0 + 0.815 * Hc, Z1 - (udzial - 0.02) * Hc), Z0 + 0.870 * Hc, 0.004):
        sl = glowa_pkt[np.abs(glowa_pkt[:, 2] - z) < 0.004]
        if len(sl) < 30:
            continue
        szer = np.percentile(sl[:, 0], 95) - np.percentile(sl[:, 0], 5)
        if najl is None or szer < najl[1]:
            najl = (float(z), float(szer))
    return najl


def _skora(c) -> bool:
    r, g, b = c[0], c[1], c[2]
    return r > g > b and (r - b) / max(r, 1e-3) > 0.28 and r - g > 0.08 and 0.25 < r < 0.97 and g / max(r, 1e-3) > 0.55


def _tekstura(ob):
    nt = ob.data.materials[0].node_tree
    bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    im = bsdf.inputs["Base Color"].links[0].from_node.image
    w, h = im.size
    return np.array(im.pixels[:], dtype=np.float32).reshape(h, w, 4)


def _klasy_skory(bm, px, z_od, z_do):
    """{indeks ściany: czy skóra} w pasie wysokości; wygładzone głosem większości sąsiadów."""
    h, w = px.shape[:2]
    uvl = bm.loops.layers.uv.active
    bm.faces.ensure_lookup_table()
    klasy = {}
    for f in bm.faces:
        if not (z_od <= f.calc_center_median().z <= z_do):
            continue
        u = sum(l[uvl].uv[0] for l in f.loops) / len(f.loops)
        v = sum(l[uvl].uv[1] for l in f.loops) / len(f.loops)
        klasy[f.index] = _skora(px[min(h - 1, max(0, int(v * h))), min(w - 1, max(0, int(u * w))), :3])
    for _ in range(4):
        nowe = {}
        for i, s in klasy.items():
            sas = [klasy[g.index] for e in bm.faces[i].edges for g in e.link_faces if g.index != i and g.index in klasy]
            nowe[i] = (sum(sas) * 2 > len(sas)) if len(sas) >= 3 else s
        klasy = nowe
    return klasy


def _usun_strzepy(bm, z_szyi, maks_scian=400, zasieg=0.12) -> int:
    bm.faces.ensure_lookup_table()
    widziane, strzepy = set(), []
    for f0 in bm.faces:
        if f0.index in widziane:
            continue
        stos, komp = [f0], []
        widziane.add(f0.index)
        while stos:
            f = stos.pop(); komp.append(f)
            for e in f.edges:
                for g in e.link_faces:
                    if g.index not in widziane:
                        widziane.add(g.index); stos.append(g)
        cz = sum(f.calc_center_median().z for f in komp) / len(komp)
        if len(komp) < maks_scian and abs(cz - z_szyi) < zasieg:
            strzepy += komp
    bmesh.ops.delete(bm, geom=strzepy, context="FACES")
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    return len(strzepy)


def podmien(cialo, sciezka_glowy: str, udzial: float) -> dict:
    """cialo: obiekt postaci w docelowej skali (metry, stoi na z=0, przekształcenia zastosowane).
    udzial: jaką część wysokości postaci obejmował kadr głowy w trellis_partia.py."""
    Pc = np.array([tuple(v.co) for v in cialo.data.vertices])
    Z0, Z1 = float(Pc[:, 2].min()), float(Pc[:, 2].max())
    Hc = Z1 - Z0
    glowa = _wczytaj_glowe(sciezka_glowy)
    Pg = np.array([tuple(v.co) for v in glowa.data.vertices])
    M, blad, skala = _icp(Pc, Pg, udzial, Z1, Hc)
    glowa.data.transform(M)
    Pg = np.array([tuple(v.co) for v in glowa.data.vertices])
    szyja = _szyja(Pg, Z0, Z1, Hc, udzial)
    if szyja is None:
        bpy.data.objects.remove(glowa, do_unlink=True)
        raise ValueError("nie znaleziono szyi w kadrze głowy")
    z_sz = szyja[0]
    dol = z_sz - PAS_KOLNIERZA
    px_c, px_g = _tekstura(cialo), _tekstura(glowa)

    # postać: bez wszystkiego nad szyją i bez skóry szyi nad kołnierzem
    bm = bmesh.new(); bm.from_mesh(cialo.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if any(v.co.z > z_sz + ZAKLADKA for v in f.verts)], context="FACES")
    k = _klasy_skory(bm, px_c, dol, z_sz + 0.01)
    bm.faces.ensure_lookup_table()
    bmesh.ops.delete(bm, geom=[bm.faces[i] for i, s in k.items() if s], context="FACES")
    strz_c = _usun_strzepy(bm, z_sz)
    bm.to_mesh(cialo.data); bm.free()

    # głowa: bez ramion z kadru i bez koszuli pod szyją (z zapasem dwóch pierścieni wokół skóry – bez szczelin)
    bm = bmesh.new(); bm.from_mesh(glowa.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if any(v.co.z < dol - ZAKLADKA for v in f.verts)], context="FACES")
    k = _klasy_skory(bm, px_g, dol, z_sz)
    bm.faces.ensure_lookup_table()
    skora = {i for i, s in k.items() if s}
    for _ in range(2):
        skora |= {g.index for i in list(skora) for e in bm.faces[i].edges for g in e.link_faces}
    bmesh.ops.delete(bm, geom=[bm.faces[i] for i in k if i not in skora], context="FACES")
    strz_g = _usun_strzepy(bm, z_sz)
    bm.to_mesh(glowa.data); bm.free()

    bpy.ops.object.select_all(action="DESELECT")
    glowa.select_set(True); cialo.select_set(True)
    bpy.context.view_layer.objects.active = cialo
    bpy.ops.object.join()
    return {"dopasowanie_mm": round(blad * 1000, 1), "skala_glowy": round(skala, 3),
            "szyja_m": round(z_sz, 3), "szyja_szerokosc_cm": round(szyja[1] * 100, 1),
            "usuniete_strzepy": strz_c + strz_g}
