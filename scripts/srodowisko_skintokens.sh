#!/usr/bin/env bash
# Środowisko SkinTokens (rigging): venv Python 3.11 + PyTorch 2.7 (CUDA 12.8) + requirements + flash-attn.
# Zatrzymuje się przy pierwszym błędzie. Można puszczać ponownie – pomija to, co już jest.
set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/env.sh"
export UV_LINK_MODE=copy
export UV_HTTP_TIMEOUT=300          # wolne łącze – domyślne 30 s to za mało
# PyTorch z indeksu PyTorcha, pakiety nvidia-* z pypi.org (pypi.nvidia.com zrywa pobieranie plików)
IDX="--index-url https://download.pytorch.org/whl/cu128 --extra-index-url https://pypi.org/simple --index-strategy unsafe-best-match"
cd $CODE/repos/SkinTokens
P=.venv/bin/python

echo "=== 1/4 venv Python 3.11"
[ -x $P ] || uv venv --python 3.11 .venv

echo "=== 2/4 PyTorch 2.7.0 + CUDA 12.8"
$P -c "import torch" 2>/dev/null || uv pip install --python $P torch==2.7.0+cu128 torchvision==0.22.0+cu128 torchaudio==2.7.0+cu128 $IDX
$P -c "import torch; print('torch', torch.__version__)"

echo "=== 3/4 requirements.txt (torch zostaje 2.7.0)"
uv pip install --python $P -r requirements.txt scipy torch==2.7.0+cu128 $IDX   # scipy: używane w kodzie, brak w requirements.txt

echo "=== 4/4 flash-attn z gotowego pliku (bez kompilacji)"
if ! $P -c "import flash_attn" 2>/dev/null; then
  ABI=$($P -c "import torch;print('TRUE' if torch._C._GLIBCXX_USE_CXX11_ABI else 'FALSE')")
  WHL=$(curl -s "https://api.github.com/repos/Dao-AILab/flash-attention/releases?per_page=30" \
    | jq -r --arg abi "$ABI" '.[].assets[].browser_download_url | select(test("cu12torch2\\.7cxx11abi" + $abi + "-cp311-cp311-linux_x86_64\\.whl$"))' | head -1)
  if [ -z "$WHL" ]; then echo "BRAK gotowego flash-attn dla torch 2.7 – wtedy potrzebna CUDA 12.8 do kompilacji"; exit 1; fi
  echo "plik: $WHL"
  uv pip install --python $P "$WHL"
fi

$P -c "import torch, flash_attn; print('GOTOWE: torch', torch.__version__, '| flash_attn', flash_attn.__version__, '| GPU widoczne:', torch.cuda.is_available())"
