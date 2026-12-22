#!/bin/bash
# HiGHS 1.16.1 + highs_nodelp2.patch で、ノードの LP ごとの NLP の行 (深さ・反復・行・解く前の主実行不能・境界の変更・固定) を取る。1T・600 秒
# 使い方: bash hnlp.sh <highs の実行ファイル> <置き場> 問題 ...
H=$1; S=$2; shift 2
printf "threads = 1\nmip_rel_gap = 0\ntime_limit = 600\n" > $S/opt.txt
for p in "$@"; do HIGHS_NODELP=1 OPENBLAS_NUM_THREADS=1 $H --options_file $S/opt.txt .miplib_cache/$p.mps > $S/$p.out 2> $S/$p.nlp; echo "$p $(grep -c '^NLP' $S/$p.nlp)"; done
