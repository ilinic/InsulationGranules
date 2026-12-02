#!/usr/bin/env bash
#set -euo pipefail
set +e

# MULTI-project variable (comma-separated)
: "${SIM_STEP_CLOUD_PROJECT_FOLDERS:?SIM_STEP_CLOUD_PROJECT_FOLDERS is required}"

# Required for explicit pod termination
: "${RUNPOD_POD_ID:?RUNPOD_POD_ID is required for termination}"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
RUN_ONE="${SCRIPT_DIR}/cloud_run_one.sh"

if [[ ! -x "${RUN_ONE}" ]]; then
  echo "[FATAL] ${RUN_ONE} not found or not executable"
  exit 1
fi

# Split by commas into array
IFS=',' read -r -a PROJECTS <<< "${SIM_STEP_CLOUD_PROJECT_FOLDERS}"

echo "=== Multi-run mode enabled"
echo "=== Projects count: ${#PROJECTS[@]}"

idx=0
for p in "${PROJECTS[@]}"; do
  # Trim whitespace
  p="${p#"${p%%[![:space:]]*}"}"
  p="${p%"${p##*[![:space:]]}"}"
  [[ -z "$p" ]] && continue

  idx=$((idx+1))
  echo "============================================================"
  echo "=== [${idx}] Processing project folder: ${p}"
  echo "============================================================"

  # Pass SINGLE-project variable to inner script
  SIM_STEP_CLOUD_PROJECT_FOLDER="$p" \
    "${RUN_ONE}"
done

echo "=== All ${idx} project(s) processed successfully"
echo "=== Terminating pod to prevent restarts..."

runpodctl remove pod "$RUNPOD_POD_ID" || true
exit 0
