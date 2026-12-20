#!/bin/bash
# 試作 SPARSIFY_TIE=a の P58 4T を種 2・3 で既定と並べて測る (HEAD5 の 2026-12-20 の依頼、利用者の指示「4T を種を増やして測り直して」)。
# runTA.sh と同じ形で、版は daa2d5d60 以後の先端 (両方の腕で同じ版)。種 2 を全部回してから種 3。結果は res_ta2_t4.jsonl。
cd "$(dirname "$0")/../.."
[ -z "$(git status --porcelain --untracked-files=no -- src Cargo.toml Cargo.lock)" ] || { echo "src に変更がある"; exit 1; }
P=$(python3 -c "import sys; sys.path.insert(0,'analysis/cbcimpl_20261029'); import probs; print(','.join(probs.PROBS))")
export SCC_SRC=$(git rev-parse --short=9 HEAD) OPENBLAS_NUM_THREADS=1 RP_PROBS=$P
RP_OUT=../slow240e_20261219/res_ta2_t4.jsonl python3 analysis/rootlpp_20261209/run.py D,TA 4 ${SEEDS:-2,3} 600
echo ALLDONE
