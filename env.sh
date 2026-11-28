export CODE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"   # katalog programu (tam, gdzie leży env.sh)
# ustawienia lokalne (poza gitem): env.local.sh obok, np. export MODELS=/twoj/dysk/modele
[ -f "$CODE/env.local.sh" ] && source "$CODE/env.local.sh"
export MODELS="${MODELS:-$CODE/tools/weights}"     # wagi modeli pobierane skryptami scripts/pobierz_wagi_*.sh
export HF_HOME=$MODELS/hf
export HF_TOKEN_PATH=$HOME/.cache/huggingface/token   # token z `hf auth login` zostaje w domyślnym miejscu
export PIP_CACHE_DIR=$MODELS/cache/pip
export UV_CACHE_DIR=$MODELS/cache/uv
export CONDA_PKGS_DIRS=$MODELS/cache/conda-pkgs
export TORCH_CUDA_ARCH_LIST="${TORCH_CUDA_ARCH_LIST:-8.6}"     # architektura GPU do kompilacji (8.6 = RTX 30xx); inna karta: ustaw w env.local.sh
export CUDA_DEVICE_ORDER=PCI_BUS_ID
export BLENDER=$CODE/tools/blender/blender
# po pobraniu wszystkich wag odkomentuj – od tej chwili zero sieci:
# export HF_HUB_OFFLINE=1
# export TRANSFORMERS_OFFLINE=1
