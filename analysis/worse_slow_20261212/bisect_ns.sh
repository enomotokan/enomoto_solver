#!/bin/bash
# ns1760995 の根の LP の後退の二分 (HEAD5 の依頼): 与えたコミットの src を測定用の作業木に入れてビルドし、ns1760995 を 1T で
# PRBSIMPLE=fcn・PROPROW=$PR (既定 0) で解いて根の LP の行を出す。展開は tar -m (時刻を今にする。コミットの時刻のままだと cargo が作り直しを飛ばし、前のビルドを測っていた)。結果は res_bisect.jsonl (タグ b_<コミット>_<PR>)、ログは logs/。
# 使い方 (リポジトリの根から): OPENBLAS_NUM_THREADS=1 timeout 6900 bash analysis/worse_slow_20261212/bisect_ns.sh <コミット>... 
set -e
REPO="$(cd "$(dirname "$0")/../.." && pwd)"
WT=/home/user/es_rel240b
PR=${PR:-0}
TL=${TL:-450}
for c in "$@"; do
    rm -rf "$WT/src"
    git -C "$REPO" archive "$c" src Cargo.toml Cargo.lock | tar -x -m -C "$WT"
    (cd "$WT" && CARGO_INCREMENTAL=0 RUSTFLAGS="-L /usr/local/lib -lpython3.13" pip install -q -e . 2>&1 | grep -v WARNING | tail -3)
    tag="b2_${c}_PR$PR"
    RW_OUT=res_bisect.jsonl RW_TAG=$tag python "$REPO/analysis/worse_slow_20261212/run.py" ours 1 $TL ns1760995 ENOMOTO_MIP_PRBSIMPLE=fcn ENOMOTO_MIP_PROPROW=$PR
    zcat "$REPO/analysis/worse_slow_20261212/logs/ns1760995_ours_t1_$tag.log.gz" | grep -E "presolve: rows|root LP -|root LP work|root LP stopped" | cut -c1-150 | tail -4
done
echo bisect done
