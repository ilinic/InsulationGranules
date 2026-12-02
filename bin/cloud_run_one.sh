#!/usr/bin/env bash
set +e

# --- required environment variables ---
: "${SIM_STEP_CLOUD_PROJECT_FOLDER:?SIM_STEP_CLOUD_PROJECT_FOLDER is required}"

: "${AWS_BUCKET:?AWS_BUCKET is required}"
: "${AWS_ACCESS_KEY_ID:?AWS_ACCESS_KEY_ID is required}"
: "${AWS_SECRET_ACCESS_KEY:?AWS_SECRET_ACCESS_KEY is required}"
: "${AWS_ENDPOINT_URL:?AWS_ENDPOINT_URL is required}"

AWS_REGION="${AWS_REGION:-auto}"
export AWS_ACCESS_KEY_ID AWS_SECRET_ACCESS_KEY
export AWS_DEFAULT_REGION="${AWS_REGION}"

# Early-stop & upload tuning (override via env if needed)
EARLY_STOP="${EARLY_STOP:-1}"
MIN_SIM_TIME="${MIN_SIM_TIME:-0.60}"
VEL_STOP_THRESHOLD="${VEL_STOP_THRESHOLD:-0.001}"
STABLE_ROWS_REQUIRED="${STABLE_ROWS_REQUIRED:-3}"
WATCHDOG_POLL_SEC="${WATCHDOG_POLL_SEC:-10}"
UPLOAD_LAST_VTU="${UPLOAD_LAST_VTU:-1}"
FULL_RESULTS_UPLOAD="${FULL_RESULTS_UPLOAD:-0}"

BLAZEDEM_DIR="/opt/BlazeDEM"
LOCAL_PROJECTS_DIR="${BLAZEDEM_DIR}/Projects"
LOCAL_RESULTS_DIR="${BLAZEDEM_DIR}/Results"
LOCAL_KSIM_FILE="${BLAZEDEM_DIR}/Simulation.KSim"
PACKING_SCRIPT="${BLAZEDEM_DIR}/bin/compute_packing.py"

SIM_STEP_CLOUD_PROJECT_FOLDER="${SIM_STEP_CLOUD_PROJECT_FOLDER%/}"
CASE_ID="${SIM_STEP_CLOUD_PROJECT_FOLDER}"

S3_PROJECTS_DIR="s3://${AWS_BUCKET}/${CASE_ID}/Projects/"
S3_KSIM_FILE="s3://${AWS_BUCKET}/${CASE_ID}/Simulation.KSim"
S3_RESULTS_DIR="s3://${AWS_BUCKET}/${CASE_ID}/Results/"
S3_SUMMARY_GLOBAL="s3://${AWS_BUCKET}/_summaries/${CASE_ID//\//_}.json"

# Clean local Projects/Results before run so two cases never mix
rm -rf "${LOCAL_PROJECTS_DIR:?}/"* "${LOCAL_RESULTS_DIR:?}/"*
mkdir -p "${LOCAL_PROJECTS_DIR}" "${LOCAL_RESULTS_DIR}"

echo "=== [1/6] Downloading Projects from ${S3_PROJECTS_DIR}"
aws --endpoint-url "${AWS_ENDPOINT_URL}" s3 sync \
  "${S3_PROJECTS_DIR}" "${LOCAL_PROJECTS_DIR}" \
  --delete --no-progress

echo "=== [2/6] Downloading Simulation.KSim from ${S3_KSIM_FILE}"
aws --endpoint-url "${AWS_ENDPOINT_URL}" s3 cp \
  "${S3_KSIM_FILE}" "${LOCAL_KSIM_FILE}" \
  --no-progress

echo "=== [3/6] Converting CRLF->LF for *.MAT and *.World under Projects"
find "${LOCAL_PROJECTS_DIR}" -type f \( -iname "*.mat" -o -iname "*.world" \) -print0 |
while IFS= read -r -d '' file; do
  if grep -q $'\r$' "$file"; then
    echo "[CRLF detected] Converting: $file"
    sed -i 's/\r$//' "$file"
  fi
done

echo "=== [4/6] Converting CRLF->LF for Simulation.KSim"
if [[ -f "${LOCAL_KSIM_FILE}" ]] && grep -q $'\r$' "${LOCAL_KSIM_FILE}"; then
  echo "[CRLF detected] Converting: ${LOCAL_KSIM_FILE}"
  sed -i 's/\r$//' "${LOCAL_KSIM_FILE}"
fi

echo "=== [5/6] Running BlazeDEM (EARLY_STOP=${EARLY_STOP}, MIN_SIM_TIME=${MIN_SIM_TIME}, VEL_STOP_THRESHOLD=${VEL_STOP_THRESHOLD})"
cd "${BLAZEDEM_DIR}/bin" || exit 1

LOG_FILE="${LOCAL_RESULTS_DIR}/blazedem.log"
EARLY_STOP_FLAG="${LOCAL_RESULTS_DIR}/.early_stopped"
rm -f "${EARLY_STOP_FLAG}"

START_TS=$(date +%s)
faketime "2025-11-01 12:00:00" ./Solver/BlazeDEM > "${LOG_FILE}" 2>&1 &
SOLVER_PID=$!

# Background watchdog for early-stop once settled
if [[ "${EARLY_STOP}" == "1" ]]; then
  (
    while kill -0 "${SOLVER_PID}" 2>/dev/null; do
      sleep "${WATCHDOG_POLL_SEC}"
      kill -0 "${SOLVER_PID}" 2>/dev/null || break

      SYS_FILE=$(find "${LOCAL_RESULTS_DIR}" -type f -name "System_DEM*.txt" 2>/dev/null | head -n 1)
      [[ -z "${SYS_FILE}" || ! -f "${SYS_FILE}" ]] && continue

      VTU_COUNT=$(find "${LOCAL_RESULTS_DIR}" -type f -name "*.vtu" 2>/dev/null | wc -l)
      [[ "${VTU_COUNT}" -lt 2 ]] && continue

      if python3 - "${SYS_FILE}" "${MIN_SIM_TIME}" "${VEL_STOP_THRESHOLD}" "${STABLE_ROWS_REQUIRED}" <<'PY'
import sys
path, min_t, vel_thr, req_n = sys.argv[1], float(sys.argv[2]), float(sys.argv[3]), int(sys.argv[4])
rows = []
with open(path, "r", encoding="utf-8", errors="ignore") as f:
    for line in f:
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        if len(parts) >= 2:
            try:
                rows.append((float(parts[0]), float(parts[1])))
            except ValueError:
                pass
if len(rows) < req_n:
    sys.exit(1)
last = rows[-req_n:]
if last[-1][0] >= min_t and all(v <= vel_thr for _, v in last):
    print(f"[WATCHDOG] Settled at t={last[-1][0]:.3f}s (AvgVel={last[-1][1]:.6g} <= {vel_thr})")
    sys.exit(0)
sys.exit(1)
PY
      then
        echo "[WATCHDOG] Stopping BlazeDEM early (PID=${SOLVER_PID})..."
        touch "${EARLY_STOP_FLAG}"
        sleep 2
        kill -TERM "${SOLVER_PID}" 2>/dev/null || true
        sleep 5
        kill -KILL "${SOLVER_PID}" 2>/dev/null || true
        break
      fi
    done
  ) &
  WATCHDOG_PID=$!
fi

wait "${SOLVER_PID}"
SOLVER_EXIT=$?
END_TS=$(date +%s)
WALL_TIME_S=$((END_TS - START_TS))

if [[ -n "${WATCHDOG_PID:-}" ]]; then
  kill "${WATCHDOG_PID}" 2>/dev/null || true
  wait "${WATCHDOG_PID}" 2>/dev/null || true
fi

EARLY_STOPPED=0
[[ -f "${EARLY_STOP_FLAG}" ]] && EARLY_STOPPED=1
rm -f "${EARLY_STOP_FLAG}"

echo "=== BlazeDEM finished: exit=${SOLVER_EXIT}, wall_time=${WALL_TIME_S}s, early_stopped=${EARLY_STOPPED}"

echo "=== [6/6] Computing packing fraction in container & uploading to R2"
SUMMARY_JSON="${LOCAL_RESULTS_DIR}/summary.json"
PROFILE_CSV="${LOCAL_RESULTS_DIR}/profile.csv"
LAST_VALID_VTU=""

# Try VTUs from newest to oldest in case the newest was truncated during crash/stop
mapfile -t VTUS < <(find "${LOCAL_RESULTS_DIR}" -type f -name "*.vtu" -printf "%T@ %p\n" 2>/dev/null | sort -rn | awk '{print $2}')
for vtu in "${VTUS[@]}"; do
  if python3 "${PACKING_SCRIPT}" "${vtu}" --case-id "${CASE_ID}" --summary-json "${SUMMARY_JSON}" --profile-csv "${PROFILE_CSV}"; then
    LAST_VALID_VTU="${vtu}"
    break
  else
    echo "[WARNING] Failed to parse VTU (possibly truncated): ${vtu}"
  fi
done

# Enrich summary.json with run metadata (or create minimal failure summary)
python3 - "${SUMMARY_JSON}" "${CASE_ID}" "${SOLVER_EXIT}" "${WALL_TIME_S}" "${EARLY_STOPPED}" "${LAST_VALID_VTU}" <<'PY'
import json, sys
from pathlib import Path
p = Path(sys.argv[1])
case_id, exit_code, wall_s, early, vtu = sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), bool(int(sys.argv[5])), sys.argv[6]
data = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"case_id": case_id}
data["solver_exit_code"] = exit_code
data["wall_time_s"] = wall_s
data["early_stopped"] = early
if vtu:
    data["status"] = "early_stopped" if early else ("ok" if exit_code == 0 else "completed_with_warning")
else:
    data["status"] = "failed_no_vtu"
p.write_text(json.dumps(data, indent=2), encoding="utf-8")
PY

if [[ "${FULL_RESULTS_UPLOAD}" == "1" ]]; then
  aws --endpoint-url "${AWS_ENDPOINT_URL}" s3 sync \
    "${LOCAL_RESULTS_DIR}" "${S3_RESULTS_DIR}" \
    --no-progress || echo "[WARNING] Full results upload failed"
else
  for f in "${SUMMARY_JSON}" "${PROFILE_CSV}" "${LOG_FILE}"; do
    if [[ -f "$f" ]]; then
      aws --endpoint-url "${AWS_ENDPOINT_URL}" s3 cp "$f" "${S3_RESULTS_DIR}$(basename "$f")" --no-progress || echo "[WARNING] Upload failed: $f"
    fi
  done

  # Upload compact 5Summary & 0Settings folders
  for sub in "5Summary" "0Settings"; do
    SUB_DIR=$(find "${LOCAL_RESULTS_DIR}" -type d -name "${sub}" 2>/dev/null | head -n 1)
    if [[ -n "${SUB_DIR}" ]]; then
      aws --endpoint-url "${AWS_ENDPOINT_URL}" s3 sync "${SUB_DIR}" "${S3_RESULTS_DIR}${sub}/" --no-progress || true
    fi
  done

  if [[ "${UPLOAD_LAST_VTU}" == "1" && -n "${LAST_VALID_VTU}" && -f "${LAST_VALID_VTU}" ]]; then
    aws --endpoint-url "${AWS_ENDPOINT_URL}" s3 cp "${LAST_VALID_VTU}" "${S3_RESULTS_DIR}$(basename "${LAST_VALID_VTU}")" --no-progress || true
  fi
fi

if [[ -f "${SUMMARY_JSON}" ]]; then
  aws --endpoint-url "${AWS_ENDPOINT_URL}" s3 cp "${SUMMARY_JSON}" "${S3_SUMMARY_GLOBAL}" --no-progress || echo "[WARNING] Global summary upload failed"
fi

echo "=== Cleaning local Results directory before next iteration"
rm -rf "${LOCAL_RESULTS_DIR:?}/"*

exit 0
