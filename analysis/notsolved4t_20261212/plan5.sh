#!/bin/bash
# LCGLEAFLEN の葉の仕事を手間に数える直し (app1-2 1T の根の LP の後退) の確かめ (2026-12-12)。
# リポジトリの根から: bash analysis/notsolved4t_20261212/plan5.sh。止まったら同じコマンドで続きから
set -u
export OPENBLAS_NUM_THREADS=1
export PYTHONPATH=${HS116:-/root/hs116}
for k in $(env | grep -o "^ENOMOTO_[A-Z0-9_]*"); do unset $k; done
cd "$(dirname "$0")/../.."
D=analysis/notsolved4t_20261212
# app1-2: 1T・4T × 既定・=0 (120 秒の回で根の LP に届かなかった)
OUT=res_app.jsonl TL=120 python3 $D/run.py app1-2:1:1:def app1-2:1:1:leaf0 app1-2:4:1:def app1-2:4:1:leaf0
# P58 1T: 根の LP の秒を既定と =0 で比べる
mapfile -t P < analysis/rowsymh_20261210/p58.txt
a=(); for p in "${P[@]}"; do a+=("$p:1:1:def" "$p:1:1:leaf0"); done
OUT=res_det_lf2.jsonl TL=60 python3 $D/run.py "${a[@]}"
[ -s $D/lf2_check_default.out ] || python analysis/protoscreen_20261124/check_default.py > $D/lf2_check_default.out 2>&1
OUT=res_turia2.jsonl TL=600 python3 $D/run.py neos-4413714-turia:4:1:def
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
mkdir -p $D/logs
for th in 1 4; do for f in "${F[@]}"; do
  n=${f%%|*}; c=${f#*|}; o=$D/logs/lf2_fuzz_${n}_t$th.out
  [ -s $o ] && grep -q '^rc=' $o && continue
  { echo "== ${n}_t$th: ENOMOTO_MIP_THREADS=$th $c"; env ENOMOTO_MIP_THREADS=$th $c > $o.tmp 2>&1; echo "rc=$?" >> $o.tmp; grep -c '^BAD' $o.tmp | sed 's/^/BAD 件数 /'; tail -2 $o.tmp; } ; mv $o.tmp $o
done; done 2>&1 | tee -a $D/lf2_fuzz.out
echo all-done-plan5
