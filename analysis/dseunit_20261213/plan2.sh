#!/bin/bash
# plan2: ENOMOTO_DSE_UNIT_TICK を `dbc` (binv_row の疎版 `b` とクロスオーバーの先読み `c` を足す) にした確かめ (2026-12-13)。
# 形: n = 既定 (dbc)、d = 前の既定 (DSE 重みだけ)、n2 = 既定の 2 回目
# リポジトリの根から: bash analysis/dseunit_20261213/plan2.sh。止まったら同じコマンドで続きから
set -u
export OPENBLAS_NUM_THREADS=1
export PYTHONPATH=${HS116:-/root/hs116}
for k in $(env | grep -o "^ENOMOTO_[A-Z0-9_]*"); do unset $k; done
cd "$(dirname "$0")/../.."
D=analysis/dseunit_20261213
[ -s $D/check_default_p2.out ] || python analysis/protoscreen_20261124/check_default.py > $D/check_default_p2.out 2>&1
# P58 1T 60 秒: 既定を 2 回 (決定性) と前の既定 d
mapfile -t P < analysis/rowsymh_20261210/p58.txt
a=(); for p in "${P[@]}"; do a+=("$p:1:1:n" "$p:1:1:d" "$p:1:1:n2"); done
OUT=res2_p58.jsonl TL=60 python3 $D/run.py "${a[@]}"
F=(
"smallcoef|ENOMOTO_MIP_REL_GAP=1e-9 python3 analysis/highsfix_20261211/fuzz_smallcoef.py 2000 0"
"tiny|ENOMOTO_MIP_REL_GAP=1e-9 python3 benchmarks/equiv2_bug_20261022/fuzz_tiny.py 400 0"
"highs|ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_vs_highs.py 300"
"objint|python3 analysis/objint_20261112/fuzz_objint.py 1000 0"
"slack|python3 analysis/wrongans_20261112/seed14/fuzz_slack.py 1000 0"
"domcol|python3 analysis/pregd_20261128/fuzz_domcol.py 2000 0"
"eqlit|python3 analysis/eqlit_20261209/fuzz_eqlit.py 300 0"
"fc|ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_fixed_charge.py 300 0"
"bigbound|ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_bigbound.py 300 0"
"bigm|ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_bigm.py 300 0"
"sym2|ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_symmetric.py 300 0 2"
"symrestart|python3 analysis/knowstore_20261208/fuzz_symrestart.py 200 0"
)
for th in 1 4; do for f in "${F[@]}"; do
  n=${f%%|*}; c=${f#*|}; o=$D/logs/fuzz2_${n}_t$th.out
  [ -s $o ] && grep -q '^rc=' $o && continue
  { echo "== ${n}_t$th: ENOMOTO_MIP_THREADS=$th $c"; env ENOMOTO_MIP_THREADS=$th $c > $o.tmp 2>&1; echo "rc=$?" >> $o.tmp; grep -c '^BAD' $o.tmp | sed 's/^/BAD 件数 /'; tail -2 $o.tmp; } ; mv $o.tmp $o
done; done 2>&1 | tee -a $D/fuzz2.out
echo all-done-plan2
