#!/usr/bin/env bash
# Wagi bez bramki (nie wymagają tokena HF).
set -u
source "$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/env.sh"
export HF_HUB_DISABLE_SYMLINKS_WARNING=1
T=$MODELS/trellis2
ok=0
hf download microsoft/TRELLIS.2-4B --local-dir $T/TRELLIS.2-4B || ok=1
hf download microsoft/TRELLIS-image-large --include "ckpts/ss_dec_conv3d_16l8_fp16*" --local-dir $T/TRELLIS-image-large || ok=1
hf download ZhengPeng7/BiRefNet --local-dir $T/BiRefNet || ok=1
# SkinTokens: tylko dwa checkpointy (repo ma też zbiory treningowe, ich nie chcemy) + config Qwen3-0.6B bez wag,
# dokładnie to, co robi download.py --model; układ katalogów zgodny z repo (experiments/, models/).
hf download VAST-AI/SkinTokens experiments/skin_vae_2_10_32768/last.ckpt experiments/articulation_xl_quantization_256_token_4/grpo_1400.ckpt --local-dir $MODELS/skintokens || ok=1
hf download Qwen/Qwen3-0.6B --exclude "*.bin" --exclude "*.safetensors" --local-dir $MODELS/skintokens/models/Qwen3-0.6B || ok=1
du -sh $T/* $MODELS/skintokens/* 2>/dev/null
exit $ok
