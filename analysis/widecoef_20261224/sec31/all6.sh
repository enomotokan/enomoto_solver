# 引き継いだ誤差を捨てない直し (31 節) の一式: k0 = 以前、k1 = 1 列の行だけ、k3 = 列が残る行も。3 つの札は既定で入り
S=/tmp/claude-0/s/690987479085/scratchpad; R=/home/user/enomoto_solver; export PATH=$S/venv/bin:$PATH LIB=$S/liba ENOMOTO_MIP_PACKALNS=0
for a in 0 1 3; do bash $S/fa/run.sh x1_k$a 0 16000 1 2 ENOMOTO_T_ROWERR_KEEP=$a; done
for a in 0 1 3; do bash $S/fa/run.sh xe_k$a 0 8000 1 2 WIDE_EQ=all ENOMOTO_T_ROWERR_KEEP=$a; bash $S/fa/run.sh xe2_k$a 7486 7500 1 1 WIDE_EQ=all ENOMOTO_T_ROWERR_KEEP=$a; done
for a in 0 1 3; do seq 0 100 5999 | xargs -P 2 -I{} env ENOMOTO_T_ROWERR_KEEP=$a PYTHONPATH=$LIB/python OPENBLAS_NUM_THREADS=1 ENOMOTO_MIP_REL_GAP=1e-9 ENOMOTO_MIP_THREADS=1 sh -c "ulimit -t 300; python3 $R/analysis/highsfix_20261211/fuzz_smallcoef.py 100 {} 5 2>/dev/null | grep -aE '^(BAD|UNSOLVED|bad)' > $S/fa/xs_k${a}_{}.txt"
echo "smallcoef k$a BAD $(cat $S/fa/xs_k${a}_*.txt | grep -c ^BAD) UNS $(cat $S/fa/xs_k${a}_*.txt | grep -c ^UNS) $(date -u +%H:%M)"; done
for a in 0 1; do bash $S/fa/run.sh x4_k$a 0 2000 4 1 ENOMOTO_T_ROWERR_KEEP=$a; done
