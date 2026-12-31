S=$1; cd /home/user/enomoto_solver
bash scripts/build_checked.sh 2>&1 | grep -E "^error|Finished" -A9
rm -rf $S/x8; cp -r python $S/x8; rm -f $S/x8/enomoto_solver/_core.so
echo "== irish の並べ替え"
for t in 1 0; do for s in s4 s6 s7; do echo "$S/n3/$s/irish-electricity.mps 700 ENOMOTO_LPCHECK_TIGHT=$t"; done; done | xargs -P3 -L1 python3 $S/full.py $S/x8
export OPENBLAS_NUM_THREADS=1 PYTHONPATH=$S/x8 ENOMOTO_DEBUG_LPCHECK=1
f(){ n=$1; shift; env "$@" > $S/h_$n.out 2> $S/h_$n.err < /dev/null; echo "-- $n"; grep -hE "^(seed|bad)|Traceback" $S/h_$n.out $S/h_$n.err; echo "締めた解き直し $(grep -c 'LPCHECK: tightened' $S/h_$n.err)"; }
F="python3 scripts/lp_fuzz_wide.py"
echo "== fuzz 内点法 1T"; for a in 0 1 2; do f ipm$a WIDE_SOLVER=ipm_crossover WIDE_THREADS=1 $F 15000 $((100000+a*20000)) lp & done; wait
echo "== fuzz 4T"; f ipm4 WIDE_SOLVER=ipm_crossover WIDE_THREADS=4 $F 15000 200000 lp; f auto4 WIDE_SOLVER=auto WIDE_THREADS=4 $F 15000 220000 lp
echo "== fuzz MIP"; for a in 0 1 2; do f mip$a A=1 $F 4000 $((300000+a*10000)) mip & done; wait; f mip4 ENOMOTO_MIP_THREADS=4 $F 4000 340000 mip
