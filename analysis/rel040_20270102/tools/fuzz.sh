#!/bin/bash
# 両方の版で同じ種の fuzz を回す (計測の前。台はこれだけに使う): fuzz.sh <A|B> <1|4>。結果は /home/user/rel040/fuzz/。
# scripts/fuzz_all.sh の一式と、LP の fuzz (4 つの解き方、係数の広い LP)、広い係数の MIP (wide・wideint・smallcoef)。塊ごとに再開できる (rc=0 の塊は飛ばす)。
v=$1 T=$2 R=/home/user/enomoto_solver F=/home/user/rel040/fuzz; export v T R OPENBLAS_NUM_THREADS=1; J=$([ $T = 1 ] && echo 4 || echo 2); mkdir -p $F
[ -s $F/all_t${T}_$v.txt ] || { bash $R/scripts/fuzz_all.sh $T REL040=1 $v /home/user/rel040/$v/python $F $J > $F/all_t${T}_$v.tmp 2>&1; mv $F/all_t${T}_$v.tmp $F/all_t${T}_$v.txt; }
export O=$F/x_t${T}_$v PYTHONPATH=/home/user/rel040/$v/python ENOMOTO_MIP_THREADS=$T WIDE_THREADS=$T; mkdir -p $O; cd /
one() { n=$1; s=$2; shift 2; grep -q "^rc=0" $O/$n.txt 2>/dev/null && return; case $n in lpx_*) set -- "$@";; esac
  timeout $s python3 "$@" < /dev/null > $O/$n.tmp 2> $O/$n.err; rc=$?; tail -c 20000 $O/$n.err > $O/$n.e; mv $O/$n.e $O/$n.err; echo "rc=$rc" >> $O/$n.tmp; mv $O/$n.tmp $O/$n.txt; }
export -f one
{ for m in simplex auto ipm_crossover interior; do echo lpx_$m 900 $R/scripts/lp_fuzz_vs_highs.py 3000 $m; done
  for a in $(seq 0 1000 9000); do echo lpw_$a 600 $R/scripts/lp_fuzz_wide.py 1000 $a lp; done
  for a in $(seq 1810000 500 1813500); do echo mipw_$a 900 $R/scripts/lp_fuzz_wide.py 500 $a mip; done
  for a in $(seq 0 500 3500) $(seq 3000000 500 3003500); do echo wint_$a 300 $R/scripts/mip_fuzz_wideint.py 500 $a; done
  for a in 9310000 9310250 9310500 9340000 9340250; do for k in small wide; do echo wf${k}_$a 1500 $R/analysis/midfuzz_20261225/wfz.py $k $a 250 $T; done; done
} | xargs -P $J -L1 bash -c 'one "$@"' _
echo "$v ${T}T 塊 $(ls $O/*.txt | wc -l) rc≠0: $(grep -L '^rc=0' $O/*.txt | xargs -r -n1 basename | tr '\n' ' ')"
