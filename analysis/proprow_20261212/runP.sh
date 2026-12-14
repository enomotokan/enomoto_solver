#!/bin/bash
# PROPROW s の P58 比べ (HEAD5 の 2026-12-12 の依頼): P58 × 1T・4T × 種 1・2 × 60 秒、既定と s (analysis/rootlpp_20261209/run.py の腕)。
# 使い方 (リポジトリの根から): bash analysis/proprow_20261212/runP.sh ビルド 腕 (腕は D,S か、LCGLEAFLEN=0 を両腕に付けるなら D0,S0)
# 入っているビルドの src がビルドのコミットと同じかを確かめてから回す。止まったら同じコマンドで続きから (済んだ行は飛ばす)。
# 出力 analysis/proprow_20261212/res_p58_t1.jsonl・res_p58_t4.jsonl。1T を全部回してから 4T (ほかの計測と並べない)。
set -e
cd "$(dirname "$0")/../.."
BUILD=$1; ARMS=${2:-D,S}
git diff --quiet "$BUILD" HEAD -- src Cargo.toml Cargo.lock || { echo "HEAD の src がビルド $BUILD と違う"; exit 1; }
[ -z "$(git status --porcelain --untracked-files=no -- src Cargo.toml Cargo.lock)" ] || { echo "src に変更がある"; exit 1; }
P=$(python3 -c "import sys; sys.path.insert(0,'analysis/cbcimpl_20261029'); import probs; print(','.join(probs.PROBS))")
export SCC_SRC=$(git rev-parse --short=9 HEAD) OPENBLAS_NUM_THREADS=1 RP_PROBS=$P
RP_OUT=../proprow_20261212/res_p58_t1.jsonl python analysis/rootlpp_20261209/run.py $ARMS 1 1,2 60
RP_OUT=../proprow_20261212/res_p58_t4.jsonl python analysis/rootlpp_20261209/run.py $ARMS 4 1,2 60
echo ALLDONE
