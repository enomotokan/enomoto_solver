#!/bin/bash
# plan4: PARLCG の流しの形 (`u`・`v`、6 節) の比べ (2026-12-13)。
# 形: d4 = 既定、h4 = PRBPAR=1 PARHOLD=prc、hu = h4 + PARLCG=u、hv = h4 + PARLCG=v。d4r・hur は種 1 の繰り返し (決定性の比べ)
# リポジトリの根から: bash analysis/parlcg_20261213/plan4.sh。止まったら同じコマンドで続きから
set -u
export OPENBLAS_NUM_THREADS=1
export PYTHONPATH=${HS116:-/root/hs116}
for k in $(env | grep -o "^ENOMOTO_[A-Z0-9_]*"); do unset $k; done
cd "$(dirname "$0")/../.."
D=analysis/parlcg_20261213
# 1) 6 問 4T 120 秒、種 2 本
a=(); for p in chromaticindex512-7 chromaticindex1024-7 bnatt400 bnatt500 noswot traininstance2; do for s in 1 2; do for t in d4 h4 hu hv; do a+=("$p:4:$s:$t"); done; done; done
OUT=res4_six.jsonl TL=120 python3 $D/run.py "${a[@]}"
# 2) P58 + lcgproof 4T 60 秒、種 2 本 (種 1 は既定と hu を 2 回)
mapfile -t P < <({ cat analysis/rowsymh_20261210/p58.txt; tr " " "\n" < analysis/eqlit_20261209/lcgproof.txt; } | awk 'NF && !s[$1]++')
a=(); for p in "${P[@]}"; do for s in 1 2; do for t in d4 h4 hu hv; do a+=("$p:4:$s:$t"); done; done; a+=("$p:4:1:d4r" "$p:4:1:hur"); done
OUT=res4_p58l.jsonl TL=60 python3 $D/run.py "${a[@]}"
# 3) fuzz 4T (PRBPAR=1 PARHOLD=prc PARLCG=u・v)
F=(
"sym2|ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_symmetric.py 300 0 2"
"symrestart|python3 analysis/knowstore_20261208/fuzz_symrestart.py 200 0"
"objint|python3 analysis/objint_20261112/fuzz_objint.py 1000 0"
"tiny|ENOMOTO_MIP_REL_GAP=1e-9 python3 benchmarks/equiv2_bug_20261022/fuzz_tiny.py 400 0"
"highs|ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_vs_highs.py 300"
"slack|python3 analysis/wrongans_20261112/seed14/fuzz_slack.py 1000 0"
"eqlit|python3 analysis/eqlit_20261209/fuzz_eqlit.py 300 0"
"bigbound|ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_bigbound.py 300 0"
)
for m in u v; do for f in "${F[@]}"; do
  n=${f%%|*}; c=${f#*|}; o=$D/logs/fuzz4_${n}_${m}.out
  [ -s $o ] && grep -q '^rc=' $o && continue
  { echo "== ${n}_${m}: ENOMOTO_MIP_PRBPAR=1 ENOMOTO_MIP_PARHOLD=prc ENOMOTO_MIP_PARLCG=$m ENOMOTO_MIP_THREADS=4 $c"; env ENOMOTO_MIP_PRBPAR=1 ENOMOTO_MIP_PARHOLD=prc ENOMOTO_MIP_PARLCG=$m ENOMOTO_MIP_THREADS=4 $c > $o.tmp 2>&1; echo "rc=$?" >> $o.tmp; grep -c '^BAD' $o.tmp | sed 's/^/BAD 件数 /'; tail -2 $o.tmp; } ; mv $o.tmp $o
done; done 2>&1 | tee -a $D/fuzz4.out
echo all-done-plan4
