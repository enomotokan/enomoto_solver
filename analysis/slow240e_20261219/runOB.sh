#!/bin/bash
# 試作 PROPB=rctl を P58 × 600 秒で同じ版の上で比べる (HEAD5 の 2026-12-20 の依頼 (B))。g (OBJPROP_REDO) が既定になった後なので、腕は
# 既定 (D、g あり)・G0 (g なし = 前の既定)・B (既定 + PROPB=rctl)・BG0 (PROPB=rctl で g なし)。
# analysis/rootlpp_20261209/run.py の腕 D・G0・B・BG0 を、問題ごとに続けて同じ台で回す。
# 使い方 (リポジトリの根から): TH=1 SEEDS=1 timeout 6900 bash analysis/slow240e_20261219/runOB.sh (止めたら残った解き手を止めてから同じコマンドで続きから)
# 結果は res_ob2_t${TH}.jsonl (種 S を別の台で回すときは OUTSUF で名前を分ける)
cd "$(dirname "$0")/../.."
[ -z "$(git status --porcelain --untracked-files=no -- src Cargo.toml Cargo.lock)" ] || { echo "src に変更がある"; exit 1; }
P=$(python3 -c "import sys; sys.path.insert(0,'analysis/cbcimpl_20261029'); import probs; print(','.join(probs.PROBS))")
export SCC_SRC=$(git rev-parse --short=9 HEAD) OPENBLAS_NUM_THREADS=1 RP_PROBS=$P
RP_OUT=../slow240e_20261219/res_ob2_t${TH:-1}${OUTSUF}.jsonl python3 analysis/rootlpp_20261209/run.py D,G0,B,BG0 ${TH:-1} ${SEEDS:-1} 600
echo ALLDONE
