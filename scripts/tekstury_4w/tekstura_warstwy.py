# Tekstura warstwami (kolejność autora 1.11.2026): TRELLIS (baza) -> profile -> góra -> tył -> przód; każda kolejna warstwa
# TWARDO zakrywa poprzednie wszędzie, gdzie jej kamera widzi powierzchnię, bez mieszania i bez przeliczania koloru (kolory dopasowane wcześniej na PNG).
# Wejście (zmienne przed exec): OBIEKT, KATALOG, TRELLIS, CEL, KADR (m, domyślnie 2); obrazy <widok>_rej.png, <widok>_rej_odl.png
# (4000×4000, kadr KADR × KADR m, dół na z = -0,11 – jak wzorce_postaci.py).
import os
import time
import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree

t0 = time.monotonic()
KADR = globals().get("KADR", 2.0)                  # bok kadru wzorców (m) – większy dla postaci wyższych niż 1,85 m
KAT_MIN = globals().get("KAT_MIN", float(os.environ.get("TEKSTURA_KAT_MIN", 0.05)))   # cos kąta do kamery; przód/tył sięgają aż do krawędzi sylwetki
WYGL_NORMALNYCH = int(os.environ.get("TEKSTURA_WYGL_NORMALNYCH", 20))   # wygładzanie normalnych do testu kąta (mniej = ostrzej przy krawędziach, np. kaptur)
o = bpy.data.objects[OBIEKT]; me = o.data; nv = len(me.vertices)
WARSTWY = [("profil_lewy", (1, 0, 0), (0, 1, 0), (0, 0, 1)), ("profil_prawy", (-1, 0, 0), (0, -1, 0), (0, 0, 1)),
           ("tyl", (0, 1, 0), (-1, 0, 0), (0, 0, 1)), ("przod", (0, -1, 0), (1, 0, 0), (0, 0, 1))]   # kierunek do kamery, prawo kamery, góra kamery
# góra (kamera nad głową, prawo +X, góra obrazu +Y = tył postaci); kolejność autora: profile -> góra -> tył -> przód
if not os.environ.get("TEKSTURA_BEZ_GORY"):        # TEKSTURA_BEZ_GORY=1: test bez warstwy z góry
    WARSTWY = WARSTWY[:2] + [("gora", (0, 0, 1), (1, 0, 0), (0, 1, 0))] + WARSTWY[2:]
if os.environ.get("TEKSTURA_TYLKO"):               # test: tylko wskazane warstwy, np. TEKSTURA_TYLKO=tyl,przod
    WARSTWY = [w for w in WARSTWY if w[0] in os.environ["TEKSTURA_TYLKO"].split(",")]
SRODEK_Z = KADR / 2 - 0.11          # środek kadru w pionie dla widoków bocznych; dla góry/dołu kadr wyśrodkowany na (0,0)
def uv_widoku(co_, r, g):
    """Współrzędne (u, v) w kadrze wzorca: u wzdłuż prawa kamery, v wzdłuż góry kamery; kadr KADR × KADR."""
    r = np.array(r, np.float32); g = np.array(g, np.float32)
    u = (co_ @ r + KADR / 2) / KADR
    v = (co_ @ g + (0.11 if abs(g[2]) > 0.5 else KADR / 2)) / KADR
    return u, v
def obraz(plik):
    """Obraz z KATALOG pod nazwą z prefiksem postaci (bez pomyłki z obrazami innej postaci o tej samej nazwie pliku)."""
    nazwa = f"{OBIEKT}_{plik}"
    img = bpy.data.images.get(nazwa)
    if img is None or bpy.path.abspath(img.filepath) != KATALOG + plik:
        if img is not None:
            bpy.data.images.remove(img)
        img = bpy.data.images.load(KATALOG + plik); img.name = nazwa
    else:
        img.reload()
    return img


for n, *_ in WARSTWY:
    obraz(f"{n}_rej.png"); obraz(f"{n}_rej_odl.png")
bpy.data.images[TRELLIS].reload()
co = np.empty(nv * 3, np.float32); me.vertices.foreach_get("co", co); co = co.reshape(-1, 3)
no = np.empty(nv * 3, np.float32); me.vertices.foreach_get("normal", no); no = no.reshape(-1, 3).astype(np.float64)
ed = np.empty(len(me.edges) * 2, np.int32); me.edges.foreach_get("vertices", ed); ed = ed.reshape(-1, 2)
a, b = ed[:, 0], ed[:, 1]
dl = np.linalg.norm(co[a] - co[b], axis=1).astype(np.float64)
st = np.maximum(np.bincount(ed.ravel(), minlength=nv), 1).astype(np.float64)


def wygladz(x, n=1):
    for _ in range(n):
        s = np.zeros_like(x); np.add.at(s, a, x[b]); np.add.at(s, b, x[a])
        x = s / (st[:, None] if x.ndim == 2 else st)
    return x


def piksele(img):
    S = img.size[0]; px = np.empty(S * S * 4, np.float32); img.pixels.foreach_get(px)
    return px.reshape(S, S, 4), S


def gleboko_ok(u, v, glab, R=5, N=1000, zapas=0.02):
    """Bufor głębi (N×N, 2 mm/px), max-filtr promienia R: punkt tuż za bliższą krawędzią bryły odpada."""
    x = np.clip((u * N).astype(int), 0, N - 1); y = np.clip((v * N).astype(int), 0, N - 1)
    zb = np.full((N, N), -1e9); np.maximum.at(zb, (y, x), glab)
    m = zb.copy()
    for dx in range(-R, R + 1):
        for dy in range(-R, R + 1):
            if dx * dx + dy * dy <= R * R:
                m = np.maximum(m, np.roll(np.roll(zb, dy, 0), dx, 1))
    return glab > m[y, x] - zapas


ns = wygladz(no.copy(), WYGL_NORMALNYCH)
ns /= np.maximum(np.linalg.norm(ns, axis=1), 1e-9)[:, None]
bvh = BVHTree.FromPolygons([v.co for v in me.vertices], [p.vertices for p in me.polygons])
alfy, widoczne, odleglosci, wsp = {}, {}, {}, {}
for n, d, r, g in WARSTWY:
    d = np.array(d, np.float64)
    u, v = uv_widoku(co, r, g)
    widac = (ns @ d > KAT_MIN) & (no @ d > 0)
    pxo, So = piksele(obraz(f"{n}_rej_odl.png"))
    odl = pxo[np.clip((v * So).astype(int), 0, So - 1), np.clip((u * So).astype(int), 0, So - 1), 0] * 255
    widac &= odl > 8                                                   # wewnątrz postaci na zdjęciu (> 4 mm od krawędzi)
    widac &= gleboko_ok(u, v, (co @ d.astype(np.float32)).astype(np.float64))
    dv = Vector(d)
    for i in np.flatnonzero(widac):
        if bvh.ray_cast(Vector((co[i] + d * 0.015).tolist()), dv)[0] is not None:
            widac[i] = False
    widoczne[n], odleglosci[n], wsp[n] = widac, odl, (u, v)
    alfy[n] = widac.astype(np.float64)                        # 1 = ta warstwa, 0 = to, co pod spodem; bez przenikania
    if f"wymus_{n}" in me.attributes and not os.environ.get("TEKSTURA_BEZ_WYMUS"):      # udział widoku wymuszony po położeniu (np. twarz) – jak zwykły rzut, bez szarpania na kawałkach siatki
        wm = np.empty(nv, np.float32); me.attributes[f"wymus_{n}"].data.foreach_get("value", wm)
        alfy[n] = np.maximum(alfy[n], wm * np.clip((odl - 8) / 16, 0, 1))      # tylko wewnątrz postaci na zdjęciu (poza nią wypełnione tło)
    at = me.attributes.get(f"a_{n}") or me.attributes.new(f"a_{n}", "FLOAT", "POINT")
    at.data.foreach_set("value", alfy[n].astype(np.float32))
T = {"widocznosc+brzegi": time.monotonic() - t0}

# materiał: TRELLIS, potem kolejne warstwy po kolei (alfa 0/1 per wierzchołek – każda przykrywa poprzednią)
t = time.monotonic()
if "bake_warstwy" in bpy.data.materials:
    bpy.data.materials.remove(bpy.data.materials["bake_warstwy"])
m = bpy.data.materials.new("bake_warstwy"); m.use_nodes = True
N = m.node_tree.nodes; L = m.node_tree.links
for x in list(N):
    N.remove(x)
geo = N.new("ShaderNodeNewGeometry"); sep = N.new("ShaderNodeSeparateXYZ"); L.new(geo.outputs["Position"], sep.inputs[0])
mv = N.new("ShaderNodeMapRange"); mv.inputs[1].default_value, mv.inputs[2].default_value = -0.11, KADR - 0.11
mv.inputs[3].default_value, mv.inputs[4].default_value = 0, 1; L.new(sep.outputs[2], mv.inputs[0])
tr = N.new("ShaderNodeTexImage"); tr.image = bpy.data.images[TRELLIS]
if "UV_tekstura" in me.uv_layers:          # siatka poprawiana (nowe wyspy UV): TRELLIS czytany ze starego UV, wypalanie do UV_tekstura
    uvt = N.new("ShaderNodeUVMap"); uvt.uv_map = "UVMap"; L.new(uvt.outputs[0], tr.inputs[0])
    me.uv_layers.active = me.uv_layers["UV_tekstura"]
kolor = tr.outputs["Color"]
for n, d, r, g in WARSTWY:
    dp = N.new("ShaderNodeVectorMath"); dp.operation = "DOT_PRODUCT"; L.new(geo.outputs["Position"], dp.inputs[0])
    dp.inputs[1].default_value = r
    mu = N.new("ShaderNodeMapRange"); mu.inputs[1].default_value, mu.inputs[2].default_value = -KADR / 2, KADR / 2
    mu.inputs[3].default_value, mu.inputs[4].default_value = 0, 1; L.new(dp.outputs["Value"], mu.inputs[0])
    if abs(g[2]) > 0.5:
        pion = mv.outputs[0]
    else:                                   # góra/dół: pion obrazu = oś Y postaci, kadr wyśrodkowany
        dg = N.new("ShaderNodeVectorMath"); dg.operation = "DOT_PRODUCT"; L.new(geo.outputs["Position"], dg.inputs[0]); dg.inputs[1].default_value = g
        mg = N.new("ShaderNodeMapRange"); mg.inputs[1].default_value, mg.inputs[2].default_value = -KADR / 2, KADR / 2
        mg.inputs[3].default_value, mg.inputs[4].default_value = 0, 1; L.new(dg.outputs["Value"], mg.inputs[0]); pion = mg.outputs[0]
    cc = N.new("ShaderNodeCombineXYZ"); L.new(mu.outputs[0], cc.inputs[0]); L.new(pion, cc.inputs[1])
    tx = N.new("ShaderNodeTexImage"); tx.image = bpy.data.images[f"{OBIEKT}_{n}_rej.png"]; tx.interpolation = "Cubic"; tx.extension = "EXTEND"
    L.new(cc.outputs[0], tx.inputs[0])
    al = N.new("ShaderNodeAttribute"); al.attribute_name = f"a_{n}"
    mx = N.new("ShaderNodeMix"); mx.data_type = "RGBA"
    L.new(al.outputs["Fac"], mx.inputs["Factor"]); L.new(kolor, mx.inputs[6]); L.new(tx.outputs["Color"], mx.inputs[7])
    kolor = mx.outputs[2]
em = N.new("ShaderNodeEmission"); L.new(kolor, em.inputs[0])
out = N.new("ShaderNodeOutputMaterial"); L.new(em.outputs[0], out.inputs[0])
tc = N.new("ShaderNodeTexImage"); tc.image = bpy.data.images[CEL]; N.active = tc
gotowy = o.data.materials[0]; o.data.materials[0] = m
for ob in bpy.context.view_layer.objects:
    ob.select_set(False)
o.select_set(True); bpy.context.view_layer.objects.active = o
sc = bpy.context.scene; sc.render.engine = "CYCLES"; sc.cycles.device = "CPU"; sc.cycles.samples = 1
bpy.ops.object.bake(type="EMIT")
o.data.materials[0] = gotowy
T["wypalanie"] = time.monotonic() - t
WYNIK = {"pokrycie": {n: round(float((alfy[n] > 0.5).mean()), 3) for n, *_ in WARSTWY}, 
         "czasy_s": {k: round(v, 1) for k, v in T.items()}, "razem_s": round(time.monotonic() - t0, 1)}
