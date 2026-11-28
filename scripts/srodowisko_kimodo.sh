#!/usr/bin/env bash
# Środowisko Kimodo (ruch postaci z tekstu): venv Python 3.10 + PyTorch 2.6 (CUDA 12.4, z cache) + kimodo[all].
# Osobne środowisko, bo Kimodo wymaga transformers==5.1.0 (TRELLIS potrzebuje <5).
# Zatrzymuje się przy pierwszym błędzie. Można puszczać ponownie – pomija to, co już jest.
set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/env.sh"
export UV_LINK_MODE=copy UV_HTTP_TIMEOUT=300
E=$CODE/envs/kimodo
P=$E/bin/python
# PyTorch z indeksu PyTorcha, reszta z pypi.org (pypi.nvidia.com zrywa pobieranie plików)
IDX="--index-url https://download.pytorch.org/whl/cu124 --extra-index-url https://pypi.org/simple --index-strategy unsafe-best-match"

echo "=== 1/3 venv Python 3.10 -> envs/kimodo"
[ -x $P ] || uv venv --python 3.10 $E

echo "=== 2/3 PyTorch 2.6.0 + CUDA 12.4 (z cache po TRELLIS)"
$P -c "import torch" 2>/dev/null || uv pip install --python $P torch==2.6.0+cu124 $IDX
$P -c "import torch; print('torch', torch.__version__)"

echo "=== 3/3 kimodo[all] z GitHuba (torch zostaje 2.6.0)"
$P -c "import kimodo" 2>/dev/null || uv pip install --python $P "kimodo[all] @ git+https://github.com/nv-tlabs/kimodo.git" torch==2.6.0+cu124 $IDX
uv pip freeze --python $P > $CODE/configs/kimodo.freeze.txt

$P -c "import torch, kimodo, transformers; print('GOTOWE: torch', torch.__version__, '| transformers', transformers.__version__, '| GPU widoczne:', torch.cuda.is_available())"
ls $E/bin/ | grep -E "^kimodo" | sed 's/^/  komenda: /'
