#!/bin/bash
# ENOMOTO_MIP_NODELP_BFRT_GROUP=h の既定化の確かめ (HEAD5 の依頼・利用者の判断、2026-12-12)。リポジトリの根から: bash analysis/lpwarm_20261211/hdef.sh
# savsched_oom_20261211/plan3.sh と同じ形。同時に 1 つ。止まったら同じコマンドで続きから (fuzz は .out があれば飛ばす、run_det.py は済んだ行を飛ばす)
set -u
export OPENBLAS_NUM_THREADS=1
for k in $(env | grep -o "^ENOMOTO_[A-Z0-9_]*"); do unset $k; done
cd "$(dirname "$0")/../.."
source .venv/bin/activate
D=analysis/lpwarm_20261211
[ -s $D/hdef_check_default.out ] || python analysis/protoscreen_20261124/check_default.py > $D/hdef_check_default.out 2>&1
[ -s $D/hdef_check_default_off.out ] || python analysis/protoscreen_20261124/check_default.py ENOMOTO_MIP_NODELP_BFRT_GROUP=0 > $D/hdef_check_default_off.out 2>&1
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
  n=${f%%|*}; c=${f#*|}; o=$D/logs/hdef_fuzz_${n}_t$th.out
  [ -s $o ] && grep -q '^rc=' $o && continue
  { echo "== ${n}_t$th: ENOMOTO_MIP_THREADS=$th $c"; env ENOMOTO_MIP_THREADS=$th $c > $o.tmp 2>&1; echo "rc=$?" >> $o.tmp; grep -c '^BAD' $o.tmp | sed 's/^/BAD 件数 /'; tail -2 $o.tmp; } ; mv $o.tmp $o
done; done 2>&1 | tee -a $D/hdef_fuzz.out
mapfile -t P < analysis/rowsymh_20261210/p58.txt
a=(); for p in "${P[@]}"; do for t in d1 d2; do a+=("$p:1:1:$t"); done; done
OUT=hdef_det.jsonl TL=60 python3 $D/run_det.py "${a[@]}"
echo hdef-done
