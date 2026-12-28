#!/bin/bash
# 主単体の仕上げの軸の照合の比べ: [ENOMOTO_...=] bash pc.sh <試験の実行ファイル> <LP の置き場> <LP> <モード> <名>
LD_LIBRARY_PATH=/usr/local/lib ENOMOTO_DEBUG_EXT_ITERS=1 OPENBLAS_NUM_THREADS=1 ENOMOTO_REPLAY_LP=$2/$3 ENOMOTO_REPLAY_MODE=$4 timeout 90 $1 simplex::mip_lp::tests::replay_cut_lp --exact --ignored --nocapture 2>&1 | awk -v h="$3 $4 $5" '/main_loop_iters/{split($2,a,"=");m=m" "a[2]} /broke down/{b++} /pivot check failed/{c++} /handoff_iters=/{split($NF,a,"=");k=k" "a[2]} /REPLAY/{r=$0} END{print h" | 本体"m" | 主単体"k" | 破綻 "b+0" | 照合落ち "c+0" | "r}'
