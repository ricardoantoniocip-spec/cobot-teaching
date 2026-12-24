#!/bin/sh
# Entry point for the Isaac Sim test on a rented L40S (Hugging Face Jobs, image nvcr.io/nvidia/isaac-sim:5.1.0).
# Results go to /work (the private dataset mounted read-write). Usage: job.sh smoke|full [extra args]
MODE=${1:-smoke}
shift
OUT=/work/results/$MODE
mkdir -p "$OUT" || { OUT=/tmp/results/$MODE; mkdir -p "$OUT"; }
set -x
date -u
nvidia-smi || true
id
ISAAC=/isaac-sim
PY=$ISAAC/python.sh
SRC=$(cd "$(dirname "$0")" && pwd)  # the start command has already downloaded the repo
ls -la "$SRC/bundle/arm" "$SRC/bundle/arm/meshes/"
export ACCEPT_EULA=Y PRIVACY_CONSENT=Y OMNI_KIT_ACCEPT_EULA=YES
if [ "$MODE" = smoke ]; then
  timeout 1200 $PY "$SRC/run_isaac_tests.py" --bundle "$SRC/bundle" --out "$OUT" --smoke "$@"
else
  timeout 4200 $PY "$SRC/run_isaac_tests.py" --bundle "$SRC/bundle" --out "$OUT" "$@"
fi
echo "exit $?"
date -u
