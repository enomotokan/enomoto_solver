#!/bin/bash
# ROOTLCG の比べ: bash analysis/rootlcg_20261206/run.sh  (res.jsonl に足す。済んだ回は飛ばす)
# 組 A: chromaticindex512-7・1024-7・bnatt400・bnatt500 × 1T・4T × 種 1〜2 × {def, l}、600 秒
# 組 B (損の見張り): mzzv42z・neos17・qiu・swath1 × 1T × 種 1 × {def, l}、600 秒
# 組 C (持ち越しの比べ): ARMS="def_k l_k" で組 A・B の問題を 1T 種 1 だけ (C=1)。`_k` は ENOMOTO_MIP_LCG1=k も付ける
# arm は def か ENOMOTO_MIP_ROOTLCG の値 (`_k` を付けると LCG1=k も)。RES で結果のファイルを変える (既定 res.jsonl)。ログ (ENOMOTO_MIP_LOG) は $LLOG (既定 /tmp) に gzip で残す (コミットしない)
set -u
cd "$(dirname "$0")/../.."
PY=${KPY:-python3}; LOGD=${LLOG:-/tmp}; mkdir -p "$LOGD"
R=${RES:-analysis/rootlcg_20261206/res.jsonl}; touch $R
one() { # 問題 スレッド 種 arm
  local p=$1 t=$2 s=$3 arm=$4
  if grep -q "\"problem\": \"$p\", \"threads\": $t, \"arm\": \"$arm\", \"seed\": $s," $R; then return; fi
  local E="" a0=${arm%_k}; [ $a0 != def ] && E="ENOMOTO_MIP_ROOTLCG=$a0"; [ $a0 != $arm ] && E="$E ENOMOTO_MIP_LCG1=k"
  local LOG="$LOGD/rootlcg_${p}_t${t}_${arm}_s$s.log.gz"
  local OUT=$(env $E ENOMOTO_MIP_THREADS=$t ENOMOTO_T_MIP_SEED=$s ENOMOTO_MIP_LOG=1 timeout 900 $PY scripts/run_miplib_benchmark.py --worker-ours .miplib_cache/$p.mps --time-limit 600 --threads $t 2> >(gzip > "$LOG") | tail -1)
  sleep 1
  local L=$(zcat "$LOG" | grep -E "ROOTLCG|closed the gap|LCG: Closed|LCG1 k|^MIP: restart [0-9]+ \\(" | head -16 | tr '\n' '|')
  python3 - "$p" "$t" "$arm" "$s" "$OUT" "$L" "$(git rev-parse --short HEAD)" "$R" <<'PY'
import json, sys
p, t, arm, s, out, l, h, rf = sys.argv[1:]
try:
    r = json.loads(out)
except Exception:
    r = {"status": "crash"}
row = {"problem": p, "threads": int(t), "arm": arm, "seed": int(s), "commit": h, "result": {k: r.get(k) for k in ("status", "objective", "bound", "nodes", "time", "first_solution_time")}, "log": l}
open(rf, "a").write(json.dumps(row, ensure_ascii=False) + "\n")
print(p, t, arm, s, r.get("status"), r.get("time"), r.get("objective"), r.get("nodes"), flush=True)
PY
}
if [ "${C:-0}" = 1 ]; then
  for p in ${PROBS:-chromaticindex512-7 bnatt400 bnatt500 chromaticindex1024-7} ${PROBS_B:-mzzv42z neos17 qiu swath1}; do for arm in ${ARMS:-def_k l_k}; do one $p 1 1 $arm; done; done
  exit 0
fi
for p in ${PROBS:-chromaticindex512-7 bnatt400 bnatt500 chromaticindex1024-7}; do for t in 1 4; do for s in 1 2; do for arm in ${ARMS:-def l}; do one $p $t $s $arm; done; done; done; done
for p in ${PROBS_B:-mzzv42z neos17 qiu swath1}; do for arm in ${ARMS:-def l}; do one $p 1 1 $arm; done; done
