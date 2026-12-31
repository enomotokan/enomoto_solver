# LP の広い係数の fuzz を札の切・入で回し、合わない種と、締めた解き直しの成り行きを数える
S=$1; cd /home/user/enomoto_solver
for t in 0 1; do for a in 0 1 2; do
 PYTHONPATH=$S/x6 OPENBLAS_NUM_THREADS=1 ENOMOTO_DEBUG_LPCHECK=1 ENOMOTO_LPCHECK_TIGHT=$t python3 scripts/lp_fuzz_wide.py 20000 $((a*20000)) lp > $S/fz_$t$a.out 2> $S/fz_$t$a.err < /dev/null &
done; wait; echo "== 札 $t"; tail -qn2 $S/fz_$t?.out; echo "疑い $(cat $S/fz_$t?.err | grep -c 'LPCHECK: doubtful Optimal')"; cat $S/fz_$t?.err | grep -oE "LPCHECK: tightened by [0-9]+: [A-Za-z]+" | sort | uniq -c | sort -rn | head -12; done
