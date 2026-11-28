#!/usr/bin/env bash
# Środowisko TRELLIS.2 (obraz -> siatka 3D): conda-forge Python 3.10 + PyTorch 2.6 (CUDA 12.4)
# + biblioteki + flash-attn (gotowy plik) + kompilacja 5 rozszerzeń GPU z CUDA 12.4.
# Odpowiednik ich setup.sh, ale bez regulaminu Anacondy i z zatrzymaniem przy pierwszym błędzie.
# Można puszczać ponownie – pomija to, co już jest.
set -euo pipefail
source "$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/env.sh"
E=$CODE/envs/trellis2
P=$E/bin/python
EXT=$CODE/build/extensions          # źródła rozszerzeń zostają tu (nie w /tmp), żeby było widać, co skompilowano
export CUDA_HOME=/usr/local/cuda-12.4
export PATH=$E/bin:$CUDA_HOME/bin:$PATH
export TORCH_CUDA_ARCH_LIST="8.6" MAX_JOBS=8
export PIP_DEFAULT_TIMEOUT=300 UV_HTTP_TIMEOUT=300 UV_LINK_MODE=copy
# PyTorch z indeksu PyTorcha, reszta (w tym nvidia-*) z pypi.org
IDX="--index-url https://download.pytorch.org/whl/cu124 --extra-index-url https://pypi.org/simple --index-strategy unsafe-best-match"
REPO=$CODE/repos/TRELLIS.2
ma() { $P -c "import $1" 2>/dev/null; }

echo "=== 1/8 Python 3.10 z conda-forge -> envs/trellis2"
[ -x $P ] || $CODE/miniconda3/bin/conda create -y -p $E -c conda-forge --override-channels python=3.10

echo "=== 2/8 PyTorch 2.6.0 + CUDA 12.4"
ma torch || uv pip install --python $P torch==2.6.0+cu124 torchvision==0.21.0+cu124 $IDX
$P -c "import torch; print('torch', torch.__version__)"

echo "=== 3/8 biblioteki podstawowe"
# OpenCV < 5: wersja 5.0 z pip nie czyta plików .exr (mapy oświetlenia w assets/hdri), 2026-10-22
# transformers < 5: w 5.x DINOv3ViTModel nie ma już .layer, którego używa trellis2/modules/image_feature_extractor.py
uv pip install --python $P imageio imageio-ffmpeg tqdm easydict "opencv-python-headless<5" ninja trimesh "transformers>=4.56,<5" \
  gradio==6.0.1 tensorboard pandas lpips zstandard kornia timm torch==2.6.0+cu124 $IDX
ma utils3d || uv pip install --python $P "git+https://github.com/EasternJournalist/utils3d.git@9a4eb15e4021b67b12c460c7057d642626897ec8" torch==2.6.0+cu124 $IDX
# pillow-simd to tylko szybsza wersja Pillow – jeśli się nie skompiluje, zostaje zwykły Pillow
$P -c "import PIL; exit(0 if 'post' in PIL.__version__ else 1)" 2>/dev/null || $P -m pip install pillow-simd || echo "UWAGA: pillow-simd się nie zbudował – zostaje zwykły Pillow (nie blokuje)"

echo "=== 4/8 flash-attn 2.7.3 z gotowego pliku (wersja z setup.sh TRELLIS)"
# Na sztywno 2.7.3: plik 2.8.3.post2 oznaczony cxx11abiFALSE jest w rzeczywistości zbudowany
# pod cxx11abiTRUE i nie ładuje się z torch 2.6 (undefined symbol c10::Error, 2026-10-22).
ma flash_attn || uv pip install --python $P "https://github.com/Dao-AILab/flash-attention/releases/download/v2.7.3/flash_attn-2.7.3%2Bcu12torch2.6cxx11abiFALSE-cp310-cp310-linux_x86_64.whl"

mkdir -p $EXT
buduj() {  # $1 = nazwa modułu do importu, $2 = katalog źródeł, $3.. = komenda pobrania źródeł
  local mod=$1 dir=$2; shift 2
  if ma "$mod"; then echo "$mod już jest"; return; fi
  [ -d "$dir" ] || "$@"
  $P -m pip install "$dir" --no-build-isolation
}
echo "=== 5/8 nvdiffrast (kompilacja CUDA)"
buduj nvdiffrast.torch $EXT/nvdiffrast git clone -b v0.4.0 https://github.com/NVlabs/nvdiffrast.git $EXT/nvdiffrast
echo "=== 6/8 nvdiffrec renderutils (kompilacja CUDA)"
buduj nvdiffrec_render $EXT/nvdiffrec git clone -b renderutils https://github.com/JeffreyXiang/nvdiffrec.git $EXT/nvdiffrec
echo "=== 7/8 CuMesh + FlexGEMM (kompilacja CUDA)"
buduj cumesh $EXT/CuMesh git clone --recursive https://github.com/JeffreyXiang/CuMesh.git $EXT/CuMesh
buduj flex_gemm $EXT/FlexGEMM git clone --recursive https://github.com/JeffreyXiang/FlexGEMM.git $EXT/FlexGEMM
echo "=== 8/8 o-voxel (z repo TRELLIS.2, kompilacja CUDA)"
buduj o_voxel $EXT/o-voxel cp -r $REPO/o-voxel $EXT/o-voxel

$P -c "import torch, flash_attn, nvdiffrast.torch, nvdiffrec_render, cumesh, flex_gemm, o_voxel; print('GOTOWE: torch', torch.__version__, '| flash_attn', flash_attn.__version__, '| GPU widoczne:', torch.cuda.is_available())"
