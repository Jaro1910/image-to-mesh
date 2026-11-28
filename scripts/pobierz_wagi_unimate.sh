#!/usr/bin/env bash
# Wagi UniMate – tylko zalecany model i jego ostatni checkpoint (1,19 GB; całe repo ma 65 GB)
# + enkoder tekstu flan-t5-base, tylko safetensors (0,99 GB). Razem ok. 2,2 GB.
set -u
source "$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/env.sh"
export HF_HUB_DISABLE_SYMLINKS_WARNING=1
H=$CODE/envs/unimate/bin/hf
[ -x $H ] || H=hf
ok=0
$H download Linzhan/UniMate --local-dir $MODELS/unimate \
    --include "unimate_uniml3d_f60_v3/*.json" --include "unimate_uniml3d_f60_v3/*.npy" \
    --include "unimate_uniml3d_f60_v3/checkpoints/checkpoint_step_150000.pt" || ok=1
$H download google/flan-t5-base --include "*.json" --include "spiece.model" --include "model.safetensors" || ok=1
du -sh $MODELS/unimate $HF_HOME/hub/models--google--flan-t5-base 2>/dev/null
exit $ok
