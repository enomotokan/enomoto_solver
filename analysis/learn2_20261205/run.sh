#!/bin/bash
# LEARN2 の比べ: bash analysis/learn2_20261205/run.sh  (5 問 × 種 1〜3 × {def, rept}、1T、300 秒。res.jsonl に足す。済んだ回は飛ばす)
# 切り分け: PROBS・SEEDS・ARMS で絞る (arm は def か ENOMOTO_MIP_LEARN2 の値。例 ARMS="p t re")
# ログ (ENOMOTO_MIP_LOG) は $LLOG (既定 /tmp) に gzip で残す (コミットしない)
set -u
cd "$(dirname "$0")/../.."
PY=${KPY:-python3}; LOGD=${LLOG:-/tmp}; mkdir -p "$LOGD"
R=analysis/learn2_20261205/res.jsonl; touch $R
for p in ${PROBS:-noswot mcsched bnatt400 bnatt500 chromaticindex512-7}; do for s in ${SEEDS:-1 2 3}; do for arm in ${ARMS:-def rept}; do
  if grep -q "\"problem\": \"$p\", \"arm\": \"$arm\", \"seed\": $s," $R; then continue; fi
  E=""; [ $arm != def ] && E="ENOMOTO_MIP_LEARN2=$arm"
  LOG="$LOGD/learn2_${p}_${arm}_s$s.log.gz"
  OUT=$(env $E ENOMOTO_MIP_THREADS=1 ENOMOTO_T_MIP_SEED=$s ENOMOTO_MIP_LOG=1 timeout 600 $PY scripts/run_miplib_benchmark.py --worker-ours .miplib_cache/$p.mps --time-limit 300 --threads 1 2> >(gzip > "$LOG") | tail -1)
  sleep 1
  L2=$(zcat "$LOG" | grep -E "LEARN2: learned|LEARN2 p:|LEARN2 e:|LEARN2 r:|LEARN2 t:|presolve: rows .* -> " | tail -6 | tr '\n' '|')
  python3 - "$p" "$arm" "$s" "$OUT" "$L2" "$(git rev-parse --short HEAD)" <<'PY'
import json, sys
p, arm, s, out, l2, h = sys.argv[1:]
try:
    r = json.loads(out)
except Exception:
    r = {"status": "crash"}
row = {"problem": p, "arm": arm, "seed": int(s), "commit": h, "result": {k: r.get(k) for k in ("status", "objective", "bound", "nodes", "time", "first_solution_time")}, "learn2": l2}
open("analysis/learn2_20261205/res.jsonl", "a").write(json.dumps(row, ensure_ascii=False) + "\n")
print(p, arm, s, r.get("status"), r.get("time"), r.get("objective"), r.get("nodes"), flush=True)
PY
done; done; done
