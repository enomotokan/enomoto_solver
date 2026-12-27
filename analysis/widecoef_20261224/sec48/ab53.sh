# ab53.sh: 52 節の直しの試験 (libu)
S=/tmp/claude-0/s/690987479085/scratchpad; export PATH=$S/venv/bin:$PATH OPENBLAS_NUM_THREADS=1; R=/home/user/enomoto_solver/analysis; mkdir -p $S/bf/ab53; export Z=1
g(){ k=u$1_$3_${5#*=}; LIB=$S/libu bash $S/fa/run.sh $k $1 $2 $3 $4 $5; echo "== $k $(date -u +%H:%M)"; cat $S/fa/${k}_*.txt | grep ^seed | sort -k2n; }
seq 0 100 7999 | xargs -P 3 -I{} env PYTHONPATH=$S/libu/python ENOMOTO_MIP_THREADS=1 ENOMOTO_MIP_REL_GAP=1e-9 sh -c "timeout 300 python3 $R/highsfix_20261211/fuzz_smallcoef.py 100 {} 20 > $S/bf/ab53/sc_{}.txt 2>&1"
echo "== sc"; cat $S/bf/ab53/sc_*.txt | grep -aE "^BAD|^UNSOLVED" | awk '{print $1,$2,$3,$4,$6}' | sort -k2n > $S/bf/sc53.txt; diff $S/bf/on.txt $S/bf/sc53.txt
g 0 8000 1 3 Z=1; g 5000000 5004000 1 3 WIDE_EQ=all; g 9060000 9064000 1 3 Z=1; g 900000 904000 1 3 Z=1; g 0 2000 4 1 Z=1; echo end
