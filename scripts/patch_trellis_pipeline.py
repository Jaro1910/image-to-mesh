"""Przepina pipeline.json TRELLIS.2 na lokalne wagi (dekoder, DINOv3, RMBG-2.0 od BRIA – to, z czym TRELLIS był testowany; BiRefNet nie wycinał tła z naszych obrazków (2026-10-22)).

Zawsze startuje od kopii pipeline.json.orig, więc można go puszczać wielokrotnie
(np. po ponownym pobraniu wag, które nadpisze pipeline.json).
"""
import json, os, shutil, sys
from pathlib import Path

#   python scripts/patch_trellis_pipeline.py <$MODELS/trellis2/TRELLIS.2-4B/pipeline.json> [--tlo RMBG-2.0|BiRefNet]
# Wagi w $MODELS/trellis2 (env.sh / env.local.sh). Model tła wewnątrz TRELLIS: domyślnie RMBG-2.0 (licencja niekomercyjna BRIA);
# --tlo BiRefNet = licencja MIT.
A = sys.argv[1:]
TLO = A[A.index("--tlo") + 1] if "--tlo" in A else "RMBG-2.0"
path = Path(A[0])
backup = path.with_suffix(".json.orig")
if not backup.exists():
    shutil.copy(path, backup)

T = os.environ.get("MODELS", str(Path(__file__).resolve().parents[1] / "tools/weights")) + "/trellis2"
STRINGS = {"sparse_structure_decoder": f"{T}/TRELLIS-image-large/ckpts/ss_dec_conv3d_16l8_fp16"}
MODEL_NAMES = {"image_cond_model": f"{T}/dinov3-vitl16", "rembg_model": f"{T}/{TLO}"}
hits = set()

def set_model_name(node, value):
    if isinstance(node, dict):
        for k, v in node.items():
            if k == "model_name":
                node[k] = value
                return True
            if set_model_name(v, value):
                return True
    return False

def walk(node):
    if isinstance(node, dict):
        for k, v in node.items():
            if k in STRINGS and isinstance(v, str):
                node[k] = STRINGS[k]; hits.add(k)
            elif k in MODEL_NAMES and set_model_name(v, MODEL_NAMES[k]):
                hits.add(k)
            else:
                walk(v)
    elif isinstance(node, list):
        for v in node:
            walk(v)

data = json.loads(backup.read_text())
walk(data)
missing = (STRINGS.keys() | MODEL_NAMES.keys()) - hits
if missing:
    sys.exit(f"nie znaleziono kluczy: {sorted(missing)}")
path.write_text(json.dumps(data, indent=4))
print("OK:", sorted(hits))
