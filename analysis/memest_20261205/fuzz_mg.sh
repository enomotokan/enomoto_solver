#!/bin/bash
# MEMGUARD_PRE=mk の誤答の確かめ (analysis/reg4t_20261202/fuzz_mg.sh を写したもの。7 本)。
# bash analysis/memest_20261205/fuzz_mg.sh <worktree> <印>。2 本目の印 lim は ENOMOTO_T_MIP_MEMGUARD_LIMIT を小さく (3 億バイト) して、
# 写しを持てない・各段の確かめでやめる道を通す (4 スレッド)。ログは analysis/memest_20261205/fuzz_logs/ (コミットしない)。
set -u
WT=$1; TAG=$2
D=$(cd "$(dirname "$0")" && pwd); L=$D/fuzz_logs; mkdir -p $L
cd "$WT"
export PATH="$WT/.distenv/bin:$PATH"; unset PYTHONPATH
# 試作の文字は MG_PRE で変えられる (既定 mk)
export ENOMOTO_MIP_MEMGUARD_PRE=${MG_PRE:-mk}
if [ "${TAG%lim}" != "$TAG" ]; then export ENOMOTO_T_MIP_MEMGUARD_LIMIT=300000000 ENOMOTO_MIP_THREADS=4; fi
python3 -c "import enomoto_solver as e; print(e.__file__)"
run() { name=$1; shift; echo "== $name ($TAG): $*"; "$@" > $L/${name}_$TAG.log 2>&1; echo "rc=$?"; tail -2 $L/${name}_$TAG.log; }
run fuzz_tiny env ENOMOTO_MIP_REL_GAP=1e-9 python3 benchmarks/equiv2_bug_20261022/fuzz_tiny.py 400 0
run fuzz_highs env ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_vs_highs.py 300
run fuzz_objint python3 analysis/objint_20261112/fuzz_objint.py 1000 0
run fuzz_slack python3 analysis/wrongans_20261112/seed14/fuzz_slack.py 1000 0
run fuzz_tiny2 env ENOMOTO_MIP_REL_GAP=1e-9 python3 benchmarks/equiv2_bug_20261022/fuzz_tiny.py 400 1000
run fuzz_objint2 python3 analysis/objint_20261112/fuzz_objint.py 1000 5000
run fuzz_slack2 python3 analysis/wrongans_20261112/seed14/fuzz_slack.py 1000 5000
