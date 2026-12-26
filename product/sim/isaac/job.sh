#!/bin/sh
# Entry point for the Isaac Sim test on a rented L40S (Hugging Face Jobs, image nvcr.io/nvidia/isaac-sim:6.3.0).
# Results go to /work (a private bucket mounted read-write). Usage: job.sh smoke|full|diag [extra args]
# The job log only shows its last lines, so the full output goes to a file and a short digest is printed last.
MODE=${1:-smoke}
shift
OUT=/work/results/$MODE
mkdir -p "$OUT" 2>/dev/null && touch "$OUT/.w" 2>/dev/null || { OUT=/tmp/results/$MODE; mkdir -p "$OUT"; }
ISAAC=/isaac-sim
PY=$ISAAC/python.sh
SRC=$(cd "$(dirname "$0")" && pwd)  # the start command has already downloaded the repo
export ACCEPT_EULA=Y PRIVACY_CONSENT=Y OMNI_KIT_ACCEPT_EULA=YES
FULL="$OUT/full_output.txt"
{
  date -u; id; echo "OUT=$OUT"; echo "CAPS=$NVIDIA_DRIVER_CAPABILITIES VIS=$NVIDIA_VISIBLE_DEVICES"
  nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv
  ls /usr/share/vulkan/icd.d /etc/vulkan/icd.d 2>&1
  ls /usr/lib/x86_64-linux-gnu/ | grep -E "libGLX_nvidia|libnvidia-vulkan|libnvidia-gl|libnvidia-rtcore" 2>&1
} > "$OUT/env.txt" 2>&1
if [ "$MODE" = diag ]; then
  :
elif [ "${MODE#smoke}" != "$MODE" ]; then
  timeout 900 $PY "$SRC/run_isaac_tests.py" --bundle "$SRC/bundle" --out "$OUT" --smoke "$@" > "$FULL" 2>&1
else
  timeout 4200 $PY "$SRC/run_isaac_tests.py" --bundle "$SRC/bundle" --out "$OUT" "$@" > "$FULL" 2>&1
fi
RC=$?
echo "===== digest ($MODE, exit $RC) ====="
cat "$OUT/env.txt" | head -12
grep -iE "vulkan|driver|no device|gpu foundation|rtx|error|fatal|T1|smoke|\] T[0-9]|done" "$FULL" 2>/dev/null | grep -v "^\s*$" | cut -c1-220 | head -40
[ -f "$OUT/results.json" ] && head -c 1500 "$OUT/results.json"
date -u
