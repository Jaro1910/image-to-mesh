#!/usr/bin/env bash
# Wagi za bramką – wymagają `hf auth login` i zaakceptowanych formularzy.
set -u
source "$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/env.sh"
hf auth whoami >/dev/null 2>&1 || { echo "Nie zalogowano: uruchom najpierw  hf auth login"; exit 2; }
ok=0
# DINOv3 – do lokalnego folderu, TRELLIS wskazujemy ścieżką (patch pipeline.json).
hf download facebook/dinov3-vitl16-pretrain-lvd1689m --local-dir $MODELS/trellis2/dinov3-vitl16 || ok=1
# Kimodo i Llama – do cache HF ($HF_HOME/hub), bo kimodo szuka ich po nazwie repo.
hf download nvidia/Kimodo-SOMA-RP-v1.1 || ok=1
hf download meta-llama/Meta-Llama-3-8B-Instruct --exclude "original/*" || ok=1
du -sh $MODELS/trellis2/dinov3-vitl16 $HF_HOME/hub/* 2>/dev/null
[ $ok = 0 ] && echo "GOTOWE" || echo "BYŁY BŁĘDY – zobacz wyżej (403 = formularz jeszcze nie zaakceptowany)"
exit $ok
