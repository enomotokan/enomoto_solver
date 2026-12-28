# 0.3.8 + 直し (SMALL_TERM_RELAX=63 ほか) の build (libS)・試験・生成器・fuzz・P58 1T (元の並びと並べ替え 2 通り、道筋だけ)
export S=/tmp/claude-0/s/690987479085/scratchpad; B=$S/bf; export PATH=$S/venv/bin:$PATH OPENBLAS_NUM_THREADS=1 TMPD=$S
cd $S/wtq; cargo build --release > $B/relb.out 2>&1 || { echo buildfail >> $B/relV.txt; exit 1; }
rm -rf $S/libS; mkdir -p $S/libS; cp -r python $S/libS/; cp target/release/lib_core.so $S/libS/python/enomoto_solver/_core.cpython-313-x86_64-linux-gnu.so; echo build >> $B/relV.txt
bash $B/ctS.sh > $B/ctS.txt 2>&1; echo ct >> $B/relV.txt
mkdir -p $B/sw5 $B/fzV; cd $S/wtn/analysis/control30_20261228
one() { [ $5 = - ] && W= || W=$5; ENOMOTO_MIP_THREADS=$4 PYTHONPATH=$S/$6/python timeout 1500 python3 fuzz_switch.py $2 $3 $W 2>/dev/null </dev/null | grep -a "^bad" > $S/bf/sw5/$1_$6_$3.txt; echo "$* rc=${PIPESTATUS[0]}" >> $S/bf/sw5/log.txt; }; export -f one
(for a in $(seq 26750 250 27750) $(seq 40000 250 47750) $(seq 50000 250 59750); do echo w1 250 $a 1 --wide libS; done; for a in $(seq 5000 250 6750); do echo n1 250 $a 1 - libS; done; for a in $(seq 41000 250 43750); do echo w4 250 $a 4 --wide libS; done
 for a in $(seq 60000 250 79750); do for v in libS libR libN; do echo w1 250 $a 1 --wide $v; done; done
 for a in $(seq 10000 250 19750); do for v in libS libR libN; do echo n1 250 $a 1 - $v; done; done
 for a in $(seq 60000 250 62750); do for v in libS libR; do echo w4 250 $a 4 --wide $v; done; done) | xargs -P 4 -L1 bash -c 'one "$@"' _
echo sw >> $B/relV.txt; cd /
two() { [ $1 = 0 ] && L=libR || L=libS; PYTHONPATH=$S/$L/python python3 $TMPD/wtn/analysis/midfuzz_20261225/wfz.py $2 $3 1000 $4 > $TMPD/bf/fzV/$1_$2_$4_$3.jsonl 2>/dev/null </dev/null; echo "$* rc=$?" >> $TMPD/bf/fzV/log.txt; }; export -f two
for a in 9310000 9311000 9340000 9341000; do for k in small wide; do for t in 1 4; do for v in 0 1; do echo $v $k $a $t; done; done; done; done | xargs -P 4 -L1 bash -c 'two "$@"' _
sed 's/fzU/fzV/g' $B/c_fzU.py > $B/c_fzV.py; python3 $B/c_fzV.py > $B/c_fzV.txt 2>&1; echo fz >> $B/relV.txt
sed 's/^OFF=.*/OFF=dict(ENOMOTO_T_COEF_TIGHTEN_EXACT="0",ENOMOTO_T_FORCEQ_EXACT="0",ENOMOTO_T_SMALL_TERM_RELAX="0",ENOMOTO_T_MIP_LEAF_RECHECK="0")/' $B/path58k.py > $B/path58v.py
python3 $B/path58v.py $S/libS/python 4 > $B/path58v_x1.txt 2>&1; echo x1 >> $B/relV.txt
for q in q1 q2; do CACHE=$B/c_$q python3 $B/path58v.py $S/libS/python 4 > $B/path58v_$q.txt 2>&1; echo $q >> $B/relV.txt; done
echo end >> $B/relV.txt
