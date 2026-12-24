#!/bin/sh
# Sprint 2 (TEST_PLAN_2.md) on a rented L40S (Hugging Face Jobs, image nvcr.io/nvidia/isaac-sim:6.3.0).
# Usage: job2.sh trial|sprint [extra sprint2.py args]. Results: /work/results/sprint2-<mode>/ (private bucket).
MODE=${1:-trial}
shift
OUT=/work/results/sprint2-$MODE
mkdir -p "$OUT" 2>/dev/null && touch "$OUT/.w" 2>/dev/null || { OUT=/tmp/results/sprint2-$MODE; mkdir -p "$OUT"; }
PY=/isaac-sim/python.sh
SRC=$(cd "$(dirname "$0")" && pwd)
export ACCEPT_EULA=Y PRIVACY_CONSENT=Y OMNI_KIT_ACCEPT_EULA=YES HF_HOME=/tmp/hf
FULL="$OUT/full_output.txt"
{
  date -u; nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv
  $PY -m pip install --quiet mujoco opencv-python-headless "transformers==5.27.1" timm scipy pillow 2>&1 | tail -3
  $PY -c "import torch; print('torch', torch.__version__, torch.cuda.is_available())" 2>&1 | tail -1 | grep -q "torch" \
    || $PY -m pip install --quiet torch 2>&1 | tail -2
  $PY -c "import torch, transformers, mujoco, cv2; print('torch', torch.__version__, 'cuda', torch.cuda.is_available(), 'transformers', transformers.__version__, 'mujoco', mujoco.__version__)"
  date -u
} > "$OUT/setup.txt" 2>&1
if [ "$MODE" = trial ]; then
  timeout 1500 $PY "$SRC/sprint2.py" --bundle "$SRC/bundle2" --cad "$SRC/../cad/sim-export-v7.3" --out "$OUT" --scale 0.1 --minutes 14 "$@" > "$FULL" 2>&1
else
  timeout 7500 $PY "$SRC/sprint2.py" --bundle "$SRC/bundle2" --cad "$SRC/../cad/sim-export-v7.3" --out "$OUT" --minutes 115 "$@" > "$FULL" 2>&1
fi
RC=$?
echo "===== digest ($MODE, exit $RC) ====="
cat "$OUT/setup.txt" | tail -6
grep -E "^\[ *[0-9.]+s\]" "$FULL" | grep -vE "^\s*$" | cut -c1-300 | tail -40
grep -iE "error|traceback" "$FULL" | head -15
date -u
