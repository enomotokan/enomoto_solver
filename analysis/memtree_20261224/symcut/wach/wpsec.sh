# wachplan 4T の秒 (直列・腕を交互)。me: 札なし、cut: SYMCUT、fix: SYMCUT + SYMFIXW、mew: Eug の me なし
S=/tmp/claude-0/s/646460386404/scratchpad; cd /home/user/enomoto_solver; D=$S/wps; mkdir -p $D
rm -f $S/pl.*; bash $S/pushloop.sh $S/pl > $S/pl.out 2>&1; cat $S/pl.out; echo "pid $$ memtree wpsec" > .git/measuring; trap 'rm -f .git/measuring' EXIT
for s in 1 2 3; do for a in me cut fix; do o=$D/${a}_$s.out; case $a in me) x="";; cut) x="ENOMOTO_MIP_SYMCUT=1";; fix) x="ENOMOTO_MIP_SYMCUT=1 ENOMOTO_MIP_SYMFIXW=1";; esac
OPENBLAS_NUM_THREADS=1 ENOMOTO_T_MIP_SEED=$s PYTHONPATH=/home/user/es_ab/sf2/python env ENOMOTO_MIP_LOG=1 ENOMOTO_MIP_HO4_ACFIX=d ENOMOTO_MIP_ROOTRESTART2=me $x python3 scripts/run_miplib_benchmark.py --worker-ours /home/user/miplib_dl/wachplan.mps --time-limit 600 --threads 4 > $o 2>&1
echo "$a $s $(grep -E '^\{' $o | tail -1 | python3 -c 'import sys,json; r=json.loads(sys.stdin.readline()); print(r["status"],r.get("objective"),r.get("nodes"),r.get("time"))') | $(grep -oE 'after the restart keeps [0-9]+ of [0-9]+' $o | grep -oE '[0-9]+ of [0-9]+' | tr '\n' ',')"; done; done; echo WPDONE
