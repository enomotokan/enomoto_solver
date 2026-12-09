#!/bin/bash
# 既定 (2026-12-08 から ENOMOTO_MIP_LINLEARN の既定が 1cdrg) のまま、スレッド数 $1 (既定 1) で fuzz.sh と同じ fuzz 9 本と既知の解での確かめを回す。
# ENOMOTO_MIP_LINLEARN・ENOMOTO_MIP_PRELCG は付けない。fuzz_check だけ LINLEARN_CHECK (診断で、道筋は変えない) を立て、学んだ行の数えも出す。
# リポジトリの根から: bash analysis/linlearn_20261207/fuzz_default.sh [スレッド数]。ログは analysis/linlearn_20261207/fuzzdef_t*/ (コミットしない)。
set -u
cd "$(dirname "$0")/../.."
unset ENOMOTO_MIP_LINLEARN ENOMOTO_MIP_PRELCG ENOMOTO_MIP_LINLEARN_CHECK
export ENOMOTO_MIP_THREADS=${1:-1}
L=analysis/linlearn_20261207/fuzzdef_t$ENOMOTO_MIP_THREADS; mkdir -p $L
run() { name=$1; shift; echo "== $name: $*"; sc=$(printf '%s\n' "$@" | grep '\.py$' | head -1); [ -n "$sc" ] && python3 analysis/fuzzthreads_20261207/thrcheck.py $sc 2 2>&1 >/dev/null | grep THREADS-SEEN; "$@" > $L/$name.log 2>&1; echo "rc=$?"; tail -3 $L/$name.log | grep -v "^LINLEARN"; }
run fuzz_tiny env ENOMOTO_MIP_REL_GAP=1e-9 python3 benchmarks/equiv2_bug_20261022/fuzz_tiny.py 400 0
run fuzz_highs env ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_vs_highs.py 300
run fuzz_objint python3 analysis/objint_20261112/fuzz_objint.py 1000 0
run fuzz_slack python3 analysis/wrongans_20261112/seed14/fuzz_slack.py 1000 0
run fuzz_tiny2 env ENOMOTO_MIP_REL_GAP=1e-9 python3 benchmarks/equiv2_bug_20261022/fuzz_tiny.py 400 1000
run fuzz_objint2 python3 analysis/objint_20261112/fuzz_objint.py 1000 5000
run fuzz_slack2 python3 analysis/wrongans_20261112/seed14/fuzz_slack.py 1000 5000
run fuzz_sym env ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_symmetric.py 300 0
run fuzz_sym2 env ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_symmetric.py 100 0 2
run fuzz_check env LINLEARN_FUZZ_DEFAULT=1 python3 analysis/linlearn_20261207/fuzz_check.py 1000 0
grep "LINLEARN_CHECK: checked" $L/fuzz_check.log | tail -1
echo "cut off by learned rows: $(grep -c 'LINLEARN_CHECK: .*cuts off' $L/*.log | awk -F: '{s+=$2} END {print s+0}')"
grep "^LINLEARN: " $L/fuzz_check.log | awk '{t+=$3; l+=$7; c+=$13; g+=$15} END {print "LINLEARN sum (fuzz_check): tried", t+0, "learned", l+0, "conflicts", c+0, "tightened", g+0}'
grep "^LINLEARN2: " $L/fuzz_check.log | awk '{for (i = 2; i < NF; i += 2) s[$i] += $(i+1)} END {print "LINLEARN2 sum (fuzz_check): calls", s["calls"]+0, "added", s["added"]+0, "skip", s["skip"]+0}'
