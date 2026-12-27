S=/tmp/claude-0/s/879952414304/scratchpad; O=$S/o37b; cd /home/user/es_mg; export PYTHONPATH=$S/v37b/python OPENBLAS_NUM_THREADS=1 ENOMOTO_MIP_REL_GAP=1e-9
sed "s#/home/user/es_pen/python#$S/v37b/python#; s#/home/user/enomoto_solver/scripts#/home/user/es_mg/scripts#" analysis/pentier_20261224/default_on/fuzzall.py > $O/fuzzall.py

sum(){ echo "$1 $(grep -aE '^(bad|done|BAD |REFBAD|[0-9]+ )' $O/$1.txt | tail -1 | cut -c1-230)"; }
r(){ n=$1; shift; env "$@" > $O/$n.txt 2>&1; echo "rc=$? $n $(tail -1 $O/$n.txt | cut -c1-230)" >> $O/sum.txt; }
for t in 1 4; do np=4; [ $t = 4 ] && np=2
 J(){ while [ $(jobs -rp | wc -l) -ge $np ]; do wait -n; done; r "$@" & }
 T=ENOMOTO_MIP_THREADS=$t
 for a in on; do X=A=1; [ $a = off ] && X="$OFF"
  for k in 0 1 2 3; do J ci_${a}_$t_$k$t $X $T python3 analysis/infeas_20261224/fuzz_cutinf.py 750 $((k*750)); done
  J symi_${a}_$t $X $T python3 scripts/mip_fuzz_sym_infeas.py 600 3000
  J wide_${a}_$t $X $T python3 scripts/lp_fuzz_wide.py 800 0 mip
  J wideeq_${a}_$t $X $T WIDE_EQ=all python3 scripts/lp_fuzz_wide.py 600 5000 mip
  J sc_${a}_$t $X $T python3 analysis/highsfix_20261211/fuzz_smallcoef.py 2000 0 5
 done; wait
 env -u ENOMOTO_MIP_REL_GAP python3 $O/fuzzall.py $t 300 > $O/all_$t.txt 2>&1
done; echo FZEND >> $O/sum.txt
