#!/bin/bash
# runOB.sh の続き (blend2 の誤答の直し c88193669 の後。HEAD5 の 2026-12-20 の依頼)。res_ob2_t${TH}.jsonl に足す:
# - B・BG0 (PROPB=rctl) は直した版で全問を測り直す (直す前の 02b7400a1 の B・BG0 の行は使わない)。
# - D・G0 は 02b7400a1 で済んだ行をそのまま使い (既定と g なしの道筋は直しで変わらない)、まだ無い問題だけを直した版で解く。
# 使い方: TH=1 SEEDS=1 timeout 6900 bash analysis/slow240e_20261219/runOB_fix.sh (2 時間ごとに区切って続きから)。
cd "$(dirname "$0")/../.."
[ -z "$(git status --porcelain --untracked-files=no -- src Cargo.toml Cargo.lock)" ] || { echo "src に変更がある"; exit 1; }
P=$(python3 -c "import sys; sys.path.insert(0,'analysis/cbcimpl_20261029'); import probs; print(','.join(probs.PROBS))")
F=analysis/slow240e_20261219/res_ob2_t${TH:-1}${OUTSUF}.jsonl
export SCC_SRC=$(git rev-parse --short=9 HEAD) OPENBLAS_NUM_THREADS=1
RP_PROBS=$P RP_OUT=../slow240e_20261219/res_ob2_t${TH:-1}${OUTSUF}.jsonl python3 analysis/rootlpp_20261209/run.py B,BG0 ${TH:-1} ${SEEDS:-1} 600
# D・G0 がどの版でもまだそろっていない問題
Q=$(python3 - "$F" "$P" "${TH:-1}" <<'PY'
import json, sys
f, probs, th = sys.argv[1], sys.argv[2].split(','), sys.argv[3]
have = {}
for l in open(f):
    r = json.loads(l)
    have.setdefault(r["problem"], set()).add(r["cfg"])
print(','.join(p for p in probs if not {f"D_t{th}", f"G0_t{th}"} <= have.get(p, set())))
PY
)
[ -n "$Q" ] && RP_PROBS=$Q RP_OUT=../slow240e_20261219/res_ob2_t${TH:-1}${OUTSUF}.jsonl python3 analysis/rootlpp_20261209/run.py D,G0 ${TH:-1} ${SEEDS:-1} 600
echo ALLDONE
