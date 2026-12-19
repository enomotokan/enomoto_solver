#!/bin/bash
# PRELCG の比べ: bash analysis/prelcg_20261206/run.sh  (res.jsonl に足す。済んだ回は飛ばす)
# 組 A: chromaticindex512-7・1024-7・bnatt400・bnatt500 × 1T・4T × 種 1〜2、600 秒
# 組 B (損の見張り): mzzv42z・neos17・qiu・swath1 × 1T × 種 1、600 秒
# TL で時間の上限 (秒、既定 600)。THREADS・SEEDS で組 A のスレッド・種を絞る (既定 "1 4"・"1 2")
# 腕 (ARMS、既定 "def P l Pl"): def = 既定、P = ENOMOTO_MIP_PRELCG=1、l = ENOMOTO_MIP_ROOTLCG=l、Pl = 両方
# ログ (ENOMOTO_MIP_LOG) は $LLOG (既定 /tmp) に gzip で残す (コミットしない)。RES で結果のファイルを変える
set -u
cd "$(dirname "$0")/../.."
PY=${KPY:-python3}; LOGD=${LLOG:-/tmp}; mkdir -p "$LOGD"
R=${RES:-analysis/prelcg_20261206/res.jsonl}; touch $R
envof() {
  case $1 in
    def) echo "";;
    P) echo "ENOMOTO_MIP_PRELCG=1";;
    l) echo "ENOMOTO_MIP_ROOTLCG=l";;
    Pl) echo "ENOMOTO_MIP_PRELCG=1 ENOMOTO_MIP_ROOTLCG=l";;
    *) echo "$1" | tr '+' ' ';;
  esac
}
one() { # 問題 スレッド 種 腕
  local p=$1 t=$2 s=$3 arm=$4
  if grep -q "\"problem\": \"$p\", \"threads\": $t, \"arm\": \"$arm\", \"seed\": $s," $R; then return; fi
  local E=$(envof $arm)
  local LOG="$LOGD/prelcg_${p}_t${t}_${arm}_s$s.log.gz"
  local OUT=$(env $E ENOMOTO_MIP_THREADS=$t ENOMOTO_T_MIP_SEED=$s ENOMOTO_MIP_LOG=1 timeout $(( ${TL:-600} + 300 )) $PY scripts/run_miplib_benchmark.py --worker-ours .miplib_cache/$p.mps --time-limit ${TL:-600} --threads $t 2> >(gzip > "$LOG") | tail -1)
  sleep 1
  local L=$(zcat "$LOG" | grep -E "PRELCG|ROOTLCG.*closed true|closed the gap|LCG: Closed|TRSTAT" | head -16 | cut -c1-400 | tr '\n' '|')$(zcat "$LOG" | grep -E "PRELCG summary|PRELCG Q:" | tail -2 | tr '\n' '|')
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
for p in ${PROBS-chromaticindex512-7 bnatt400 bnatt500 chromaticindex1024-7}; do for t in ${THREADS:-1 4}; do for s in ${SEEDS:-1 2}; do for arm in ${ARMS:-def P l Pl}; do one $p $t $s $arm; done; done; done; done
for p in ${PROBS_B-mzzv42z neos17 qiu swath1}; do for arm in ${ARMS:-def P l Pl}; do one $p 1 1 $arm; done; done
