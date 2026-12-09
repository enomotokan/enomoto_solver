#!/bin/bash
# 試作 `ENOMOTO_MIP_LINLEARN` (値は $2、既定 1o = 段 1 の広い方。段 2 は c を含む値) と `ENOMOTO_MIP_PRELCG=A` で、スレッド数 $1 (既定 1) の
# fuzz 7 本 + 対称性の fuzz と、既知の解での確かめ (fuzz_check.py) を回す。リポジトリの根から: bash analysis/linlearn_20261207/fuzz.sh [スレッド数] [値]
# ログは analysis/linlearn_20261207/fuzz_t*/ (コミットしない)。段 3 は d を含む値 (e も含めば C の割り算も)。
# 12-07 から台本が ENOMOTO_MIP_THREADS を Model.solve に渡す (analysis/fuzzthreads_20261207)。各本の頭に THREADS-SEEN を出す。
set -u
cd "$(dirname "$0")/../.."
export ENOMOTO_MIP_THREADS=${1:-1}
# PRELCG の値は環境変数 PRELCG で変えられる (既定 A。2026-12-09 に前処理の LCG の並列化 `N` の確かめのために足した)
export ENOMOTO_MIP_LINLEARN=${2:-1o} ENOMOTO_MIP_PRELCG=${PRELCG:-A}
L=analysis/linlearn_20261207/fuzz_t$ENOMOTO_MIP_THREADS; [ "${2:-1o}" != 1o ] && L=${L}_$2; [ "${PRELCG:-A}" != A ] && L=${L}_p$PRELCG; mkdir -p $L
run() { name=$1; shift; echo "== $name: $*"; sc=$(printf '%s\n' "$@" | grep '\.py$' | head -1); [ -n "$sc" ] && python3 analysis/fuzzthreads_20261207/thrcheck.py $sc 2 2>&1 >/dev/null | grep THREADS-SEEN; "$@" > $L/$name.log 2>&1; echo "rc=$?"; tail -3 $L/$name.log | grep -v "^LINLEARN"; grep "^LINLEARN: " $L/$name.log | awk '{t+=$3; l+=$7; c+=$13; g+=$15} END {print "LINLEARN sum: tried", t+0, "learned", l+0, "conflicts", c+0, "tightened", g+0}'; }
run fuzz_tiny env ENOMOTO_MIP_REL_GAP=1e-9 python3 benchmarks/equiv2_bug_20261022/fuzz_tiny.py 400 0
run fuzz_highs env ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_vs_highs.py 300
run fuzz_objint python3 analysis/objint_20261112/fuzz_objint.py 1000 0
run fuzz_slack python3 analysis/wrongans_20261112/seed14/fuzz_slack.py 1000 0
run fuzz_tiny2 env ENOMOTO_MIP_REL_GAP=1e-9 python3 benchmarks/equiv2_bug_20261022/fuzz_tiny.py 400 1000
run fuzz_objint2 python3 analysis/objint_20261112/fuzz_objint.py 1000 5000
run fuzz_slack2 python3 analysis/wrongans_20261112/seed14/fuzz_slack.py 1000 5000
run fuzz_sym env ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_symmetric.py 300 0
run fuzz_sym2 env ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_symmetric.py 100 0 2
run fuzz_check python3 analysis/linlearn_20261207/fuzz_check.py 1000 0
grep "LINLEARN_CHECK: checked" $L/fuzz_check.log | awk '{print}' | tail -1
echo "cut off by learned rows: $(grep -c 'LINLEARN_CHECK: .*cuts off' $L/*.log | awk -F: '{s+=$2} END {print s}')"
# 段 2 の数え (全部の fuzz の和): 解析を試した・学べた・成果で入れた
cat $L/*.log | grep "^LINLEARN2: " | awk '{for (i = 2; i < NF; i += 2) s[$i] += $(i+1)} END {print "LINLEARN2 sum: calls", s["calls"], "out", s["out"], "added", s["added"], "declined", s["declined"], "div", s["div"], "sat", s["sat"], "cdiv", s["cdiv"], "clause_like", s["clause_like"], "card", s["card"], "general", s["general"]}'
