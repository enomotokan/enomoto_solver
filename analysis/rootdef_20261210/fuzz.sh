#!/bin/bash
# 根の周りの既定化 (PRELCG=APQJUK・ROOTLCG=lo・ROOTRESTART2=me、2026-12-10。ROOTLPP=twx は見送り) の確かめの fuzz (本当の 1T・4T)。
# 環境変数 ENOMOTO_* は全部外す (新しい既定そのもの)。中身: fuzzthreads の一式 (analysis/orbgrp_20261209/fuzz_default_og.sh、
# 固定費用・巨大な境界・対称性などを含む)、大 M (mip_fuzz_bigm 500)、支配列 (fuzz_domcol 2000)、既知の解での確かめ (fuzz_check 1000)、
# EQLIT (fuzz_eqlit 300)、再スタートを早めた対称性 (fuzz_symrestart 300)。
# リポジトリの根から: bash analysis/rootdef_20261210/fuzz.sh <部分: 1・4 (そのスレッド数の一式)・sym (symrestart の 1T・4T)> >> analysis/rootdef_20261210/fuzz_<部分>.out
# (背景の 2 時間の上限に入るよう部分に分ける)
cd "$(dirname "$0")/../.."
for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done
PART=${1:?部分}
if [ "$PART" != sym ]; then t=$PART
  echo "== fuzzthreads 一式 (t$t)"
  ORBGRP_ENV="" TAG=rootdef bash analysis/orbgrp_20261209/fuzz_default_og.sh $t
  echo "== bigm (t$t)"
  ENOMOTO_MIP_THREADS=$t python3 scripts/mip_fuzz_bigm.py 500 2>/dev/null | tail -1; echo "rc=$?"
  echo "== domcol (t$t)"
  ENOMOTO_MIP_THREADS=$t ENOMOTO_MIP_REL_GAP=1e-9 python3 analysis/pregd_20261128/fuzz_domcol.py 2000 0 2>&1 | tail -3
  echo "== fuzz_check (t$t)"
  ENOMOTO_MIP_THREADS=$t ENOMOTO_MIP_LINLEARN=0 python3 analysis/linlearn_20261207/fuzz_check.py 1000 0 2>&1 | grep -v "^LINLEARN_EXT" | tail -1
  echo "== eqlit (t$t)"
  ENOMOTO_MIP_THREADS=$t ENOMOTO_MIP_REL_GAP=1e-9 python3 analysis/eqlit_20261209/fuzz_eqlit.py 300 0 2>&1 | tail -1
else
  echo "== symrestart (t1・t4)"
  bash analysis/knowstore_20261208/fuzz_symrestart.sh 300
fi
echo "== all done"
