# relV の生成器の後に、サブ MIP の控えの直しも入れた最終の版 (libW) で。0.3.8 + 直し (SMALL_TERM_RELAX=63 ほか) の build (libS)・試験・生成器・fuzz・P58 1T (元の並びと並べ替え 2 通り、道筋だけ)
export S=/tmp/claude-0/s/690987479085/scratchpad; B=$S/bf; export PATH=$S/venv/bin:$PATH OPENBLAS_NUM_THREADS=1 TMPD=$S
until [ $(wc -l < $B/sw5/log.txt) -ge 481 ]; do sleep 10; done
cd $S/wtq; cargo build --release > $B/relb.out 2>&1 || { echo buildfail >> $B/relW.txt; exit 1; }
rm -rf $S/libW; mkdir -p $S/libW; cp -r python $S/libW/; cp target/release/lib_core.so $S/libW/python/enomoto_solver/_core.cpython-313-x86_64-linux-gnu.so; echo build >> $B/relW.txt
bash $B/ctW.sh > $B/ctW.txt 2>&1; echo ct >> $B/relW.txt
mkdir -p $B/sw5 $B/fzV; cd $S/wtn/analysis/control30_20261228
one() { [ $5 = - ] && W= || W=$5; ENOMOTO_MIP_THREADS=$4 PYTHONPATH=$S/$6/python timeout 1500 python3 fuzz_switch.py $2 $3 $W 2>/dev/null </dev/null | grep -a "^bad" > $S/bf/sw5/$1_$6_$3.txt; echo "$* rc=${PIPESTATUS[0]}" >> $S/bf/sw5/log.txt; }; export -f one
(for a in $(seq 26750 250 27750) $(seq 40000 250 47750) $(seq 50000 250 59750) $(seq 60000 250 64750); do echo w1 250 $a 1 --wide libW; done; for a in $(seq 5000 250 6750) $(seq 10000 250 12250); do echo n1 250 $a 1 - libW; done; for a in $(seq 41000 250 43750) $(seq 60000 250 62750); do echo w4 250 $a 4 --wide libW; done) | xargs -P 4 -L1 bash -c 'one "$@"' _
echo sw >> $B/relW.txt; cd /
two() { [ $1 = 0 ] && L=libR || L=libW; PYTHONPATH=$S/$L/python python3 $TMPD/wtn/analysis/midfuzz_20261225/wfz.py $2 $3 1000 $4 > $TMPD/bf/fzV/$1_$2_$4_$3.jsonl 2>/dev/null </dev/null; echo "$* rc=$?" >> $TMPD/bf/fzV/log.txt; }; export -f two
for a in 9310000 9311000 9340000 9341000; do for k in small wide; do for t in 1 4; do for v in 0 1; do echo $v $k $a $t; done; done; done; done | xargs -P 4 -L1 bash -c 'two "$@"' _
sed 's/fzU/fzV/g' $B/c_fzU.py > $B/c_fzV.py; python3 $B/c_fzV.py > $B/c_fzV.txt 2>&1; echo fz >> $B/relW.txt
sed 's/^OFF=.*/OFF=dict(ENOMOTO_T_COEF_TIGHTEN_EXACT="0",ENOMOTO_T_FORCEQ_EXACT="0",ENOMOTO_T_SMALL_TERM_RELAX="0",ENOMOTO_T_MIP_LEAF_RECHECK="0",ENOMOTO_T_MIP_PRBLAST_SCOPE="0")/' $B/path58k.py > $B/path58v.py
python3 $B/path58v.py $S/libW/python 4 > $B/path58v_x1.txt 2>&1; echo x1 >> $B/relW.txt
for q in q1 q2; do CACHE=$B/c_$q python3 $B/path58v.py $S/libW/python 4 > $B/path58v_$q.txt 2>&1; echo $q >> $B/relW.txt; done
python3 $B/p58t38.py $B/p58t38_x1.jsonl > $B/p58t38.out 2>&1; echo t4x1 >> $B/relW.txt
python3 $B/p58t38.py $B/p58t38_q1.jsonl $B/c_q1 >> $B/p58t38.out 2>&1; echo t4q1 >> $B/relW.txt
echo end >> $B/relW.txt
