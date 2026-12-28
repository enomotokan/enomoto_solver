S=/tmp/claude-0/s/879952414304/scratchpad; export OPENBLAS_NUM_THREADS=1; O=$S/o38e
while pgrep -f i38e.sh >/dev/null; do sleep 5; done
cd /
r(){ PYTHONPATH=$S/$1/python timeout 1200 env $5 python3 $S/w38/rseed.py 4 $3 $2 2>/dev/null | grep -a '^RS' | sed "s/^/$1$4 /"; }
for i in $(seq 8); do for v in v37b v38e; do r $v 9118676 50 "" A=1; r $v 9122310 25 "" A=1; done; done > $O/rep7.txt
for e in A=1 ENOMOTO_T_CUT_RHS_NOISE=0 ENOMOTO_T_MIP_INT_ROWERR=3 ENOMOTO_T_ROWERR_BOUNDROW=0 ENOMOTO_T_ROWERR_LOGIC=0 ENOMOTO_T_ROWERR_SINGLE=0 ENOMOTO_T_FORCEQ_SHIFT=0 ENOMOTO_T_OFFSET_AFFINE=0 ENOMOTO_T_UNITROW_SWAP=0 ENOMOTO_T_LCG_LEAF_OPEN=0 ENOMOTO_T_MIP_POLISH_FEAS=0 ENOMOTO_T_DOUBLETON_RESIDUE=0; do r v38e 9128028 30 "/$e" $e; done > $O/tog7.txt
r v37b 9128028 30 "" A=1 >> $O/tog7.txt
python3 $S/w38/agg.py < $O/rep7.txt; cat $O/tog7.txt
# 既定の動きの確かめ (6 問、1T)
for v in v37b v38e; do echo "check_default $v"; (cd $S/r37 && PYTHONPATH=$S/$v/python python3 analysis/protoscreen_20261124/check_default.py 2>&1 | tail -12); done
echo ALL_END
