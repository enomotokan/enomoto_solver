# ab48.sh: 48 節の直し入りの版 (libk) で、広い係数の fuzz を 1T・4T で回し、続けて小さい係数・分数 1T
S=/tmp/claude-0/s/690987479085/scratchpad; export PATH=$S/venv/bin:$PATH OPENBLAS_NUM_THREADS=1; R=/home/user/enomoto_solver/analysis; mkdir -p $S/bf/ab48
g(){ k=k$1_$3_${5#*=}; LIB=$S/libk bash $S/fa/run.sh $k $1 $2 $3 $4 $5; echo "== $k $(date -u +%H:%M)"; cat $S/fa/${k}_*.txt | grep ^seed | sort -k2n; }
for r in "9055000 9060000" "5000000 5004000" "3300000 3304000" "900000 904000" "0 4000"; do for z in Z=1 WIDE_EQ=all; do g $r 1 3 $z; done; done; echo end1
for r in "5000000 5002000" "3300000 3302000" "0 2000"; do for z in Z=1 WIDE_EQ=all; do g $r 4 1 $z; done; done; echo end2
q(){ k=$1 f=$2 N=$3; seq 0 100 $((N-1)) | xargs -P 3 -I{} env PYTHONPATH=$S/libk/python ENOMOTO_MIP_THREADS=1 ENOMOTO_MIP_REL_GAP=1e-9 sh -c "timeout 300 python3 $f 100 {} $4 > $S/bf/ab48/${k}_{}.txt 2>&1"
 echo "== $k $(date -u +%H:%M) 終わった組 $(grep -lia 'bad' $S/bf/ab48/${k}_*.txt | wc -l)"; cat $S/bf/ab48/${k}_*.txt | grep -aE "^BAD|^UNSOLVED" | grep -avE "^bad(=|:)? ?0|BAD:? 0" | cut -c1-160 | sort -k2n; }
q sc $R/highsfix_20261211/fuzz_smallcoef.py 8000 20; q fr $R/infeas_20261224/fuzz_frac.py 10000 ""; echo end
