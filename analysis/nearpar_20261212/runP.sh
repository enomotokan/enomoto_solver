#!/bin/bash
# nearpar の直しの P58 1T の時間比 (既定 D と前の形 NP0): P58 × 1T × 種 1・2 × 60 秒 (analysis/rootlpp_20261209/run.py の腕)。
# リポジトリの根から: bash analysis/nearpar_20261212/runP.sh ビルド。入っているビルドの src がビルドのコミットと同じかを確かめてから回す。
# 止まったら同じコマンドで続きから (済んだ行は飛ばす)。出力 analysis/nearpar_20261212/res_p58_t1.jsonl
set -e
cd "$(dirname "$0")/../.."
BUILD=$1
git diff --quiet "$BUILD" HEAD -- src Cargo.toml Cargo.lock || { echo "HEAD の src がビルド $BUILD と違う"; exit 1; }
[ -z "$(git status --porcelain --untracked-files=no -- src Cargo.toml Cargo.lock)" ] || { echo "src に変更がある"; exit 1; }
for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done
P=$(python3 -c "import sys; sys.path.insert(0,'analysis/cbcimpl_20261029'); import probs; print(','.join(probs.PROBS))")
export SCC_SRC=$(git rev-parse --short=9 HEAD) OPENBLAS_NUM_THREADS=1 RP_PROBS=$P
RP_OUT=../nearpar_20261212/res_p58_t1.jsonl python analysis/rootlpp_20261209/run.py D,NP0 1 1,2 60
echo ALLDONE
