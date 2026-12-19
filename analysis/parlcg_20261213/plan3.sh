#!/bin/bash
# plan3: PARHOLD の `c` (根のカットの周と根のヒューリスティクスの段) の比べ (2026-12-13)。
# 先に plan2 の fuzz の残りを (直したもので) 回す。形: phr3 = PRBPAR=1 PARHOLD=pr、phc = PRBPAR=1 PARHOLD=prc
# リポジトリの根から: bash analysis/parlcg_20261213/plan3.sh。止まったら同じコマンドで続きから
set -u
export OPENBLAS_NUM_THREADS=1
export PYTHONPATH=${HS116:-/root/hs116}
cd "$(dirname "$0")/../.."
D=analysis/parlcg_20261213
bash $D/plan2.sh
for k in $(env | grep -o "^ENOMOTO_[A-Z0-9_]*"); do unset $k; done
# 1) P58 + lcgproof 4T 60 秒
mapfile -t P < <({ cat analysis/rowsymh_20261210/p58.txt; tr " " "\n" < analysis/eqlit_20261209/lcgproof.txt; } | awk 'NF && !s[$1]++')
a=(); for p in "${P[@]}"; do a+=("$p:4:1:phr3" "$p:4:1:phc"); done
OUT=res3_p58l.jsonl TL=60 python3 $D/run.py "${a[@]}"
# 2) fuzz 4T (PRBPAR=1 PARHOLD=prc)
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
for f in "${F[@]}"; do
  n=${f%%|*}; c=${f#*|}; o=$D/logs/fuzz3_${n}.out
  [ -s $o ] && grep -q '^rc=' $o && continue
  { echo "== ${n}: ENOMOTO_MIP_PRBPAR=1 ENOMOTO_MIP_PARHOLD=prc ENOMOTO_MIP_THREADS=4 $c"; env ENOMOTO_MIP_PRBPAR=1 ENOMOTO_MIP_PARHOLD=prc ENOMOTO_MIP_THREADS=4 $c > $o.tmp 2>&1; echo "rc=$?" >> $o.tmp; grep -c '^BAD' $o.tmp | sed 's/^/BAD 件数 /'; tail -2 $o.tmp; } ; mv $o.tmp $o
done 2>&1 | tee -a $D/fuzz3.out
echo all-done-plan3
