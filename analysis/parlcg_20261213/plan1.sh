#!/bin/bash
# 4T の前処理の LCG のプロービングの並列化 (ENOMOTO_MIP_PRBPAR=1、既定は切) の確かめ (2026-12-13)。
# 形: def = 既定、par = PRBPAR=1、par2 = PRBPAR=1 の 2 回目 (決定性)
# リポジトリの根から: bash analysis/parlcg_20261213/plan1.sh。止まったら同じコマンドで続きから
set -u
export OPENBLAS_NUM_THREADS=1
export PYTHONPATH=${HS116:-/root/hs116}
for k in $(env | grep -o "^ENOMOTO_[A-Z0-9_]*"); do unset $k; done
cd "$(dirname "$0")/../.."
D=analysis/parlcg_20261213
# 4 問 4T 300 秒
a=(); for p in mzzv42z chromaticindex512-7 chromaticindex1024-7 bnatt500; do a+=("$p:4:1:def" "$p:4:1:par"); done
OUT=res4.jsonl TL=300 python3 $D/run.py "${a[@]}"
# P58 + lcgproof (P58 に無い 11 問) 4T 60 秒: 既定・par・par の 2 回目
mapfile -t P < <({ cat analysis/rowsymh_20261210/p58.txt; tr " " "\n" < analysis/eqlit_20261209/lcgproof.txt; } | awk 'NF && !s[$1]++')
a=(); for p in "${P[@]}"; do a+=("$p:4:1:def" "$p:4:1:par" "$p:4:1:par2"); done
OUT=res_p58l.jsonl TL=60 python3 $D/run.py "${a[@]}"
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
for th in 4; do for f in "${F[@]}"; do
  n=${f%%|*}; c=${f#*|}; o=$D/logs/fuzz_${n}_t$th.out
  [ -s $o ] && grep -q '^rc=' $o && continue
  { echo "== ${n}_t$th: ENOMOTO_MIP_PRBPAR=1 ENOMOTO_MIP_THREADS=$th $c"; env ENOMOTO_MIP_PRBPAR=1 ENOMOTO_MIP_THREADS=$th $c > $o.tmp 2>&1; echo "rc=$?" >> $o.tmp; grep -c '^BAD' $o.tmp | sed 's/^/BAD 件数 /'; tail -2 $o.tmp; } ; mv $o.tmp $o
done; done 2>&1 | tee -a $D/fuzz.out
echo all-done-plan1
