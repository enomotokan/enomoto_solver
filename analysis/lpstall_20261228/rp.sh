#!/bin/bash
# LP 1 本を書き出した基底から解き直す: [環境変数] bash rp.sh <試験の実行ファイル> <LP の前の部分> <モード>  → 状態 反復 秒 値 と、特異・足踏みの打ち切りの回数
LD_LIBRARY_PATH=/usr/local/lib OPENBLAS_NUM_THREADS=1 ENOMOTO_DEBUG_EXT_ITERS=1 ENOMOTO_REPLAY_LP=$2 ENOMOTO_REPLAY_MODE=$3 $1 simplex::mip_lp::tests::replay_cut_lp --exact --ignored --nocapture 2>&1 | awk '/singular basis/{s++} /stalled at/{t++} /REPLAY/{r=$0} END{print r, "特異", s+0, "足踏み", t+0}'
