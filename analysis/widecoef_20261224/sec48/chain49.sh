S=/tmp/claude-0/s/690987479085/scratchpad; export PATH=$S/venv/bin:$PATH OPENBLAS_NUM_THREADS=1; R=/home/user/enomoto_solver/analysis; mkdir -p $S/bf/ab49

q(){ k=$1 f=$2 N=$3 L=$4; shift 4; seq 0 100 $((N-1)) | xargs -P 4 -I{} env PYTHONPATH=$S/libl/python ENOMOTO_MIP_THREADS=1 ENOMOTO_MIP_REL_GAP=1e-9 "$@" sh -c "timeout 300 python3 $f 100 {} $L > $S/bf/ab49/${k}_{}.txt 2>&1"
 echo "== $k $(date -u +%H:%M) 終わった組 $(grep -lia 'bad' $S/bf/ab49/${k}_*.txt | wc -l)"; cat $S/bf/ab49/${k}_*.txt | grep -aE "^BAD|^UNSOLVED" | grep -avE "^bad(=|:)? ?0|BAD:? 0" | cut -c1-160 | sort -k2n; }
O="ENOMOTO_T_MIP_BESTGUARD=1 ENOMOTO_T_OFFSET_AFFINE=0 ENOMOTO_T_FORCEQ_SHIFT=0 ENOMOTO_T_ROWERR_SINGLE=0"
mkdir -p $S/bf/ab49; q sc_on $R/highsfix_20261211/fuzz_smallcoef.py 8000 20 Z=1 > $S/bf/ab49b.txt
q fr_on $R/infeas_20261224/fuzz_frac.py 10000 "" Z=1 >> $S/bf/ab49b.txt
g(){ k=l$1_$3_${5#*=}; LIB=$S/libl bash $S/fa/run.sh $k $1 $2 $3 $4 $5; echo "== $k $(date -u +%H:%M)"; cat $S/fa/${k}_*.txt | grep ^seed | sort -k2n; }
for r in "9030000 9040000" "900000 908000" "3300000 3308000"; do g $r 1 4 Z=1 >> $S/bf/ab49b.txt; done; echo end >> $S/bf/ab49b.txt
bash $S/bf/ab38.sh > $S/bf/ab38.txt 2>&1
CACHE=/home/user/enomoto_solver/.miplib_cache python3 $S/bf/path58b.py $S/libl/python 4 > $S/bf/path58b.txt 2>&1
