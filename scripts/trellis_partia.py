"""TRELLIS.2 – partia obrazów -> modele 3D, model ładowany raz (karta 2 UI).

Użycie (środowisko envs/trellis2):  python trellis_partia.py zadanie.json
zadanie.json: {"katalog": "<output>/02_model3d", "elementy": [
    {"id", "obraz", "tyl" (ścieżka lub null), "typ", "seed", "tris", "tex", "wideo", "glowa" (bool)}, ...]}

Dla każdego elementu: <katalog>/<id>/mesh.glb, preview.mp4,
po_wycieciu.png (+ po_wycieciu_tyl.png),
oraz <katalog>/<id>.json (raport + pole „ocena” dla UI).
„glowa” (postacie ludzkie): drugi przebieg na samą głowę – kadr górnych GLOWA_UDZIAL sylwetki z tego samego obrazu –
-> mesh_glowa.glb + po_wycieciu_glowa.png. Krok clean wstawia ją w postać (scripts/blender/podmiana_glowy.py).
Na stdout tylko linie „@@ {json}” z postępem i wynikiem – resztę (TRELLIS, tqdm) kierujemy do stderr.
"""
import sys as _sys_sc, pathlib as _pl_sc; _sys_sc.path.insert(0, str(_pl_sc.Path(__file__).resolve().parents[1])); from sciezki import sciezka, CODE as KOD_PROGRAMU  # noqa: E402,E401 – ścieżki: configs/sciezki.json (UI ⚙ Ścieżki)
import os
os.environ["OPENCV_IO_ENABLE_OPENEXR"] = "1"
os.environ["PYTORCH_CUDA_ALLOC_CONF"] = "expandable_segments:True"
import json
import sys
import time
from pathlib import Path

REPO = sciezka("repo_trellis", wymagana=True)
WAGI = str(sciezka("wagi_trellis", wymagana=True))
sys.path.insert(0, str(REPO))
os.chdir(REPO)
_stdout = sys.stdout
sys.stdout = sys.stderr                     # wszystko poza naszymi komunikatami idzie do logu


def wyslij(**dane):
    _stdout.write("@@ " + json.dumps(dane, ensure_ascii=False) + "\n")
    _stdout.flush()


zadanie = json.loads(Path(sys.argv[1]).read_text())
katalog = Path(zadanie["katalog"])
elementy = zadanie["elementy"]
ETAPY = ["wycinanie tła", "generacja", "podgląd wideo", "eksport GLB"]

import cv2  # noqa: E402
import imageio  # noqa: E402
import numpy as np  # noqa: E402
import trimesh  # noqa: E402
import torch  # noqa: E402
from PIL import Image  # noqa: E402
from trellis2.pipelines import Trellis2ImageTo3DPipeline  # noqa: E402
from trellis2.renderers import EnvMap  # noqa: E402
from trellis2.utils import render_utils  # noqa: E402
import o_voxel  # noqa: E402

wyslij(etap="ładowanie modelu TRELLIS", element=0, z=len(elementy))
t0 = time.monotonic()
pipeline = Trellis2ImageTo3DPipeline.from_pretrained(WAGI)
pipeline.cuda()
ladowanie_s = round(time.monotonic() - t0, 1)
envmap = EnvMap(torch.tensor(cv2.cvtColor(cv2.imread("assets/hdri/forest.exr", cv2.IMREAD_UNCHANGED), cv2.COLOR_BGR2RGB),
                             dtype=torch.float32, device="cuda"))
_get_cond = pipeline.get_cond
_samplery = {n: getattr(pipeline, n)._inference_model for n in ("sparse_structure_sampler", "shape_slat_sampler", "tex_slat_sampler")}


def przygotuj(sciezka):
    """Wycięcie tła jak w TRELLIS + poprawka pozornej alfy z generatorów (RGBA z alfą 251–255 -> płaski kafelek)."""
    obraz = Image.open(sciezka)
    alfa = "brak"
    if obraz.mode in ("RGBA", "LA", "P"):
        obraz = obraz.convert("RGBA")
        if np.array(obraz)[:, :, 3].min() >= 235:          # alfa 235–255 z generatorów = pozorna (zając G-S-0032 miał min 240 -> płaska płytka)
            obraz, alfa = obraz.convert("RGB"), "pozorna – zrzucona"
        else:
            alfa = "prawdziwa – użyta jako maska"
    return pipeline.preprocess_image(obraz), alfa


GLOWA_UDZIAL = 0.18          # część wysokości sylwetki w kadrze głowy (twarz dostaje kilka razy więcej rozdzielczości)


def kadr_glowy(sciezka):
    """Górne GLOWA_UDZIAL sylwetki (kwadrat, białe tło, 1024 px) – sylwetka z alfy albo z nie-białych pikseli."""
    obraz = Image.open(sciezka)
    a = np.array(obraz.convert("RGBA"))
    maska = a[:, :, 3] > 128 if a[:, :, 3].min() <= 240 else a[:, :, :3].min(axis=2) < 235
    ys, xs = np.nonzero(maska)
    x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max()
    gh = int(GLOWA_UDZIAL * (y1 - y0)); cx = (x0 + x1) // 2
    rgb = Image.new("RGB", obraz.size, "white"); rgb.paste(obraz.convert("RGBA"), mask=Image.fromarray((maska * 255).astype(np.uint8)))
    g = rgb.crop((cx - gh // 2 - 20, y0 - 10, cx + gh // 2 + 20, y0 + gh + 10))
    s = max(g.size)
    plotno = Image.new("RGB", (s + 80, s + 80), "white")
    plotno.paste(g, (40 + (s - g.width) // 2, 40 + (s - g.height) // 2))
    return plotno.resize((1024, 1024), Image.LANCZOS)


def ustaw_widoki(widoki):
    """Tryb wielu widoków (z TRELLIS v1, „stochastic”) albo przywrócenie zwykłego trybu."""
    if len(widoki) == 1:
        pipeline.get_cond = _get_cond
        for n, f in _samplery.items():
            getattr(pipeline, n)._inference_model = f
        return
    pipeline.get_cond = lambda _o, rozdz, **kw: _get_cond(widoki, rozdz, **kw)
    for n, stary in _samplery.items():
        def nowy(model, x_t, t, cond, *a, _stary=stary, _krok=[0], **kw):
            i = _krok[0] % len(widoki); _krok[0] += 1
            if kw.get("neg_cond") is not None:
                kw["neg_cond"] = kw["neg_cond"][i:i + 1]
            return _stary(model, x_t, t, cond[i:i + 1], *a, **kw)
        getattr(pipeline, n)._inference_model = nowy


for nr, e in enumerate(elementy, 1):
    cel = katalog / e["id"]
    cel.mkdir(parents=True, exist_ok=True)
    raport = {"id": e["id"], "zrodlo": e["obraz"], "tyl": e.get("tyl"), "typ": e["typ"], "seed": e["seed"],
              "tris_cel": e["tris"], "tekstura": e["tex"], "wideo": e["wideo"], "ocena": None, "czas": {}}
    try:
        torch.cuda.reset_peak_memory_stats()
        t = time.monotonic()
        wyslij(etap=ETAPY[0], element=nr, z=len(elementy), id=e["id"], krok=1, kroki=4)
        obraz, raport["alfa"] = przygotuj(e["obraz"])
        obraz.save(cel / "po_wycieciu.png")
        widoki = [obraz]
        if e.get("tyl"):
            tyl, _ = przygotuj(e["tyl"])
            tyl.save(cel / "po_wycieciu_tyl.png")
            widoki.append(tyl)
        ustaw_widoki(widoki)
        raport["czas"]["wycinanie_s"] = round(time.monotonic() - t, 1)

        t = time.monotonic()
        wyslij(etap=ETAPY[1], element=nr, z=len(elementy), id=e["id"], krok=2, kroki=4)
        mesh = pipeline.run(obraz, seed=e["seed"], preprocess_image=False, pipeline_type=e["typ"])[0]
        raport["surowa_siatka"] = {                   # sam opis – plik PLY (ok. 190 MB na asset) nie jest nikomu potrzebny
            "wierzcholki": int(mesh.vertices.shape[0]),
            "trojkaty": int(mesh.faces.shape[0]),
        }
        mesh.simplify(16777216)
        raport["czas"]["generacja_s"] = round(time.monotonic() - t, 1)

        if e["wideo"]:
            t = time.monotonic()
            wyslij(etap=ETAPY[2], element=nr, z=len(elementy), id=e["id"], krok=3, kroki=4)
            klatki = render_utils.make_pbr_vis_frames(render_utils.render_video(mesh, envmap=envmap))
            imageio.mimsave(cel / "preview.mp4", klatki, fps=15)
            raport["czas"]["wideo_s"] = round(time.monotonic() - t, 1)

        t = time.monotonic()
        wyslij(etap=ETAPY[3], element=nr, z=len(elementy), id=e["id"], krok=4, kroki=4)
        glb = o_voxel.postprocess.to_glb(
            vertices=mesh.vertices, faces=mesh.faces, attr_volume=mesh.attrs, coords=mesh.coords,
            attr_layout=mesh.layout, voxel_size=mesh.voxel_size, aabb=[[-0.5, -0.5, -0.5], [0.5, 0.5, 0.5]],
            decimation_target=e["tris"], texture_size=e["tex"], remesh=True, remesh_band=1, remesh_project=0, verbose=False)
        glb.export(cel / "mesh.glb", extension_webp=True)
        raport["czas"]["eksport_s"] = round(time.monotonic() - t, 1)
        raport["trojkaty"] = int(len(glb.faces)) if hasattr(glb, "faces") else None
        del glb
        if e.get("glowa"):
            t = time.monotonic()
            wyslij(etap="przebieg na głowę", element=nr, z=len(elementy), id=e["id"], krok=4, kroki=4)
            ustaw_widoki([None])
            gl = pipeline.preprocess_image(kadr_glowy(e["obraz"]))
            gl.save(cel / "po_wycieciu_glowa.png")
            mg = pipeline.run(gl, seed=e["seed"], preprocess_image=False, pipeline_type=e["typ"])[0]
            surowa_glowa_info = {
                "wierzcholki": int(mg.vertices.shape[0]),
                "trojkaty": int(mg.faces.shape[0]),
            }
            mg.simplify(16777216)
            gg = o_voxel.postprocess.to_glb(
                vertices=mg.vertices, faces=mg.faces, attr_volume=mg.attrs, coords=mg.coords,
                attr_layout=mg.layout, voxel_size=mg.voxel_size, aabb=[[-0.5, -0.5, -0.5], [0.5, 0.5, 0.5]],
                decimation_target=e["tris"], texture_size=e["tex"], remesh=True, remesh_band=1, remesh_project=0, verbose=False)
            gg.export(cel / "mesh_glowa.glb", extension_webp=True)
            raport["glowa"] = {
                "udzial": GLOWA_UDZIAL,
                "czas_s": round(time.monotonic() - t, 1),
                "surowa_siatka": surowa_glowa_info,
            }
            del mg, gg
        raport["plik_mb"] = round((cel / "mesh.glb").stat().st_size / 1e6, 1)
        raport["vram_szczyt_gb"] = round(torch.cuda.max_memory_reserved() / 1024**3, 2)
        raport["ladowanie_modelu_s"] = ladowanie_s
        raport["utworzono"] = time.strftime("%Y-%m-%d %H:%M:%S")
        del mesh
        torch.cuda.empty_cache()
        (katalog / f"{e['id']}.json").write_text(json.dumps(raport, indent=2, ensure_ascii=False))
        wyslij(gotowe=e["id"], element=nr, z=len(elementy), raport=raport)
    except Exception as blad:              # noqa: BLE001 – jeden zły obraz nie zatrzymuje partii
        torch.cuda.empty_cache()
        wyslij(blad=f"{e['id']}: {type(blad).__name__}: {blad}", element=nr, z=len(elementy))
wyslij(koniec=True)
