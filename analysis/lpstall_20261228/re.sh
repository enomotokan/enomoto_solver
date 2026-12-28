#!/bin/bash
# RETRY_FROM_END の形の比べ: bash re.sh <試験の実行ファイル> <LP の置き場> <LP> <モード> <形>
LD_LIBRARY_PATH=/usr/local/lib ENOMOTO_DIAG_LPLONG=1 ENOMOTO_SIMPLEX_RETRY_FROM_END=$5 ENOMOTO_DEBUG_EXT_ITERS=1 OPENBLAS_NUM_THREADS=1 ENOMOTO_REPLAY_LP=$2/$3 ENOMOTO_REPLAY_MODE=$4 timeout 90 $1 simplex::mip_lp::tests::replay_cut_lp --exact --ignored --nocapture 2>&1 | awk -v h="$3 $4 $5" '/main_loop_iters/{split($2,a,"=");m=m" "a[2]} /broke down/{b++} /retry from the end basis/{e=e" "$8"/"$10} /REPLAY/{r=$0} END{print h" | 本体"m" | 破綻 "b+0" | 終わりから"e" | "r}'
