# ab52.sh: 52 節の直しの試験 (libt)
S=/tmp/claude-0/s/690987479085/scratchpad; export PATH=$S/venv/bin:$PATH OPENBLAS_NUM_THREADS=1; R=/home/user/enomoto_solver/analysis; mkdir -p $S/bf/ab52; export Z=1
g(){ k=t$1_$3_${5#*=}; LIB=$S/libt bash $S/fa/run.sh $k $1 $2 $3 $4 $5; echo "== $k $(date -u +%H:%M)"; cat $S/fa/${k}_*.txt | grep ^seed | sort -k2n; }
seq 0 100 7999 | xargs -P 3 -I{} env PYTHONPATH=$S/libt/python ENOMOTO_MIP_THREADS=1 ENOMOTO_MIP_REL_GAP=1e-9 sh -c "timeout 300 python3 $R/highsfix_20261211/fuzz_smallcoef.py 100 {} 20 > $S/bf/ab52/sc_{}.txt 2>&1"
echo "== sc"; cat $S/bf/ab52/sc_*.txt | grep -aE "^BAD|^UNSOLVED" | awk '{print $1,$2,$3,$4,$6}' | sort -k2n > $S/bf/sc52.txt; diff $S/bf/on.txt $S/bf/sc52.txt
g 5000000 5004000 1 3 WIDE_EQ=all; g 9060000 9064000 1 3 Z=1; g 0 2000 4 1 Z=1; g 9055000 9057000 4 1 Z=1; g 5000000 5002000 4 1 WIDE_EQ=all; echo end
