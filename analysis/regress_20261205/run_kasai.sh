#!/bin/bash
# kasai の 1 回: bash analysis/regress_20261205/run_kasai.sh <名札> <スレッド数> <種> <上限秒> [環境変数=値 ...]
# 名札が v021 で始まれば .v021env (0.2.1) で解く。結果は analysis/regress_20261205/res_kasai.jsonl に 1 行足す。
# ENOMOTO_MIP_LOG の標準エラーは $KLOG (既定 /tmp) に gzip で残す (コミットしない)。
set -u
cd "$(dirname "$0")/../.."
L=$1; T=$2; SD=$3; TL=$4; shift 4
PY=${KPY:-python3}
if [[ $L == v021* ]]; then PY=.v021env/bin/python; fi
LOGD=${KLOG:-/tmp}; mkdir -p "$LOGD"
LOG="$LOGD/kasai_${L}_t${T}_s${SD}.log.gz"
OUT=$(env -u PYTHONPATH $(for kv in "$@"; do printf '%s ' "$kv"; done) ENOMOTO_MIP_THREADS=$T ENOMOTO_T_MIP_SEED=$SD ENOMOTO_MIP_LOG=1 \
  timeout $((TL + 300)) $PY scripts/run_miplib_benchmark.py --worker-ours .miplib_cache/neos-3627168-kasai.mps --time-limit $TL --threads $T 2> >(gzip > "$LOG") | tail -1)
ENVS=$(printf '%s ' "$@")
python3 - "$L" "$T" "$SD" "$TL" "$ENVS" "$OUT" "$(git rev-parse --short HEAD)" <<'PY'
import json, sys
L, T, SD, TL, ENVS, OUT, H = sys.argv[1:]
try:
    r = json.loads(OUT)
except Exception:
    r = {"status": "crash", "raw": OUT[:200]}
row = {"label": L, "threads": int(T), "seed": int(SD), "tl": float(TL), "env": ENVS.strip(), "commit": H, "result": {k: r.get(k) for k in ("status", "objective", "bound", "nodes", "time", "root_bound", "first_solution_time")}}
open("analysis/regress_20261205/res_kasai.jsonl", "a").write(json.dumps(row) + "\n")
print(L, T, SD, r.get("status"), r.get("time"), r.get("objective"), r.get("bound"), r.get("nodes"), flush=True)
PY
