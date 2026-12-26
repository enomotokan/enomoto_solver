S=/tmp/claude-0/s/690987479085/scratchpad; export PATH=$S/venv/bin:$PATH LIB=$S/liba3 ENOMOTO_MIP_PACKALNS=0
N0="ENOMOTO_T_CUT_RHS_NOISE=0 ENOMOTO_T_ROWERR_BOUNDROW=0"
bash $S/fa/run.sh y1_0 0 16000 1 2 $N0; bash $S/fa/run.sh y1_1 0 16000 1 2 A=1
bash $S/fa/run.sh ye_0 0 8000 1 2 WIDE_EQ=all $N0; bash $S/fa/run.sh ye_1 0 8000 1 2 WIDE_EQ=all
bash $S/fa/run.sh y4_1 0 2000 4 1 A=1
for t in y1 ye; do echo "$t"; diff <(cat $S/fa/${t}_0_*.txt | grep ^seed | sort -k2n) <(cat $S/fa/${t}_1_*.txt | grep ^seed | sort -k2n); done
echo end
