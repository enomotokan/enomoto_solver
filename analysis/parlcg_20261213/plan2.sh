#!/bin/bash
# plan2: 休止の口 (PARHOLD) と並列の LCG (PARLCG) の比べ (2026-12-13)。
# 形: d2 = 既定、pb = PRBPAR=1、ph = + PARHOLD=p、phr = + PARHOLD=pr、lp = PRBPAR=1 + PARLCG=p、lc = PRBPAR=1 + PARLCG=c
# リポジトリの根から: bash analysis/parlcg_20261213/plan2.sh。止まったら同じコマンドで続きから
set -u
export OPENBLAS_NUM_THREADS=1
export PYTHONPATH=${HS116:-/root/hs116}
for k in $(env | grep -o "^ENOMOTO_[A-Z0-9_]*"); do unset $k; done
cd "$(dirname "$0")/../.."
D=analysis/parlcg_20261213
# 1) 並列の LCG: 8 問 4T 300 秒
a=(); for p in chromaticindex512-7 chromaticindex1024-7 bnatt400 bnatt500 noswot traininstance2 peg-solitaire-a3 highschool1-aigio; do a+=("$p:4:1:pb" "$p:4:1:lp" "$p:4:1:lc"); done
OUT=res_lcg.jsonl TL=300 python3 $D/run.py "${a[@]}"
# 2) 休止の口: P58 + lcgproof (P58 に無い 11 問) 4T 60 秒
mapfile -t P < <({ cat analysis/rowsymh_20261210/p58.txt; tr " " "\n" < analysis/eqlit_20261209/lcgproof.txt; } | awk 'NF && !s[$1]++')
a=(); for p in "${P[@]}"; do a+=("$p:4:1:d2" "$p:4:1:pb" "$p:4:1:ph" "$p:4:1:phr"); done
OUT=res2_p58l.jsonl TL=60 python3 $D/run.py "${a[@]}"
# 3) fuzz 4T (全部入り: PRBPAR=1 PARHOLD=pr と PARLCG=p / c)。対称な問題と objint は種を変えて多めに
F=(
"sym2|ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_symmetric.py 300 0 2"
"sym2b|ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_symmetric.py 300 1000 2"
"symrestart|python3 analysis/knowstore_20261208/fuzz_symrestart.py 200 0"
"objint|python3 analysis/objint_20261112/fuzz_objint.py 1000 0"
"objintb|python3 analysis/objint_20261112/fuzz_objint.py 1000 5000"
"tiny|ENOMOTO_MIP_REL_GAP=1e-9 python3 benchmarks/equiv2_bug_20261022/fuzz_tiny.py 400 0"
"highs|ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_vs_highs.py 300"
"slack|python3 analysis/wrongans_20261112/seed14/fuzz_slack.py 1000 0"
"eqlit|python3 analysis/eqlit_20261209/fuzz_eqlit.py 300 0"
"bigbound|ENOMOTO_MIP_REL_GAP=1e-9 python3 scripts/mip_fuzz_bigbound.py 300 0"
)
for m in p c; do for f in "${F[@]}"; do
  n=${f%%|*}; c=${f#*|}; o=$D/logs/fuzz2_${n}_${m}.out
  [ -s $o ] && grep -q '^rc=' $o && continue
  { echo "== ${n}_${m}: ENOMOTO_MIP_PRBPAR=1 ENOMOTO_MIP_PARHOLD=pr ENOMOTO_MIP_PARLCG=$m ENOMOTO_MIP_THREADS=4 $c"; env ENOMOTO_MIP_PRBPAR=1 ENOMOTO_MIP_PARHOLD=pr ENOMOTO_MIP_PARLCG=$m ENOMOTO_MIP_THREADS=4 $c > $o.tmp 2>&1; echo "rc=$?" >> $o.tmp; grep -c '^BAD' $o.tmp | sed 's/^/BAD 件数 /'; tail -2 $o.tmp; } ; mv $o.tmp $o
done; done 2>&1 | tee -a $D/fuzz2.out
echo all-done-plan2
