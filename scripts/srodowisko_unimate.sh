#!/usr/bin/env bash
# Środowisko UniMate (ruch dowolnego szkieletu z tekstu – zwierzęta): venv Python 3.10 + PyTorch 2.6 (CUDA 12.4, z cache)
# + zależności z repos/UniMate/requirements.txt. Repo przypina torch 2.5.1 – bierzemy 2.6.0 z cache (oszczędza kilka GB transferu).
# Zatrzymuje się przy pierwszym błędzie. Można puszczać ponownie – pomija to, co już jest.
set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/env.sh"
export UV_LINK_MODE=copy UV_HTTP_TIMEOUT=300
E=$CODE/envs/unimate
P=$E/bin/python
R=$CODE/repos/UniMate
IDX="--index-url https://download.pytorch.org/whl/cu124 --extra-index-url https://pypi.org/simple --extra-index-url https://download.blender.org/pypi/ --index-strategy unsafe-best-match"

echo "=== 1/3 venv Python 3.10 -> envs/unimate"
[ -x $P ] || uv venv --python 3.10 $E

echo "=== 2/3 PyTorch 2.6.0 + torchvision 0.21.0 (CUDA 12.4, z cache) + setuptools<81"
$P -c "import torch, torchvision" 2>/dev/null || uv pip install --python $P torch==2.6.0+cu124 torchvision==0.21.0+cu124 "setuptools<81" wheel $IDX
$P -c "import torch; print('torch', torch.__version__)"

echo "=== 3/3 zależności UniMate (bpy 4.0 ok. 390 MB, transformers, spaCy, torch-geometric, CLIP, Motion)"
grep -v -E "^(torch|torchvision)==|^--extra-index-url" $R/requirements.txt > $E/wymagania.txt
$P -c "import bpy, transformers, torch_geometric, clip, spacy, Motion" 2>/dev/null \
  || uv pip install --python $P -r $E/wymagania.txt torch==2.6.0+cu124 torchvision==0.21.0+cu124 --no-build-isolation $IDX
uv pip freeze --python $P > $CODE/configs/unimate.freeze.txt

cd $R && $P -c "import torch, bpy, transformers, unimate; print('GOTOWE: torch', torch.__version__, '| bpy', bpy.app.version_string, '| transformers', transformers.__version__, '| GPU widoczne:', torch.cuda.is_available())"
