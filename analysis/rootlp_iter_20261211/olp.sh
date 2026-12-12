#!/bin/bash
# 書き出した根の LP を当方の MIP 用の LP (TwoStageLp、全スラック基底からの冷えた始動) で解く (cut_lp_debug テスト)。
# 使い方 (作業木の根から): bash analysis/rootlp_iter_20261211/olp.sh <prefix> <秒> [環境変数=値 ...]
# 出力: `CUTLP: rep=0 status=... iters=... time=...` の行と、付けた診断の行
P=$1; T=$2; shift 2
for kv in "$@"; do export "$kv"; done
export OPENBLAS_NUM_THREADS=1
CUTLP=$P CUTLP_COLD=1 CUTLP_TIME=$T LD_LIBRARY_PATH=/usr/local/lib timeout $((T + 300)) cargo test --release \
  --config 'target.x86_64-unknown-linux-gnu.rustflags=["-C","link-arg=-L/usr/local/lib","-C","link-arg=-lpython3.13"]' \
  --lib cut_lp_debug -- --ignored --nocapture 2>&1 | grep -E "^CUTLP|^DEBUG_EXT|^PROF|^LP|^EXT"
