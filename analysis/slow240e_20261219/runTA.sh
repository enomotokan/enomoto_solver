#!/bin/bash
# 試作 SPARSIFY_TIE=a (腕 TA) を既定 (D) と P58 × 1T・4T × 種 1 × 600 秒で比べる (HEAD5 の 2026-12-19 の依頼、deep2.md 6 節)。
# analysis/rootlpp_20261209/run.py の腕 D・TA を、問題ごとに続けて同じ台で回す。1T を全部回してから 4T。止まったら同じコマンドで続きから。
# リポジトリの根から: timeout 6900 bash analysis/slow240e_20261219/runTA.sh (2 時間で止めたら、残った解き手を止めてから同じコマンド)
cd "$(dirname "$0")/../.."
[ -z "$(git status --porcelain --untracked-files=no -- src Cargo.toml Cargo.lock)" ] || { echo "src に変更がある"; exit 1; }
P=$(python3 -c "import sys; sys.path.insert(0,'analysis/cbcimpl_20261029'); import probs; print(','.join(probs.PROBS))")
export SCC_SRC=$(git rev-parse --short=9 HEAD) OPENBLAS_NUM_THREADS=1 RP_PROBS=$P
RP_OUT=../slow240e_20261219/res_ta_t1.jsonl python3 analysis/rootlpp_20261209/run.py D,TA 1 1 600
RP_OUT=../slow240e_20261219/res_ta_t4.jsonl python3 analysis/rootlpp_20261209/run.py D,TA 4 1 600
echo ALLDONE
