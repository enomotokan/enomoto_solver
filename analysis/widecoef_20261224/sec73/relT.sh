# P58 4T の後に: 0.3.8 + 直し 5 つの build (libS)・試験・生成器 (0.3.8 と同じ種・新しい種)・fuzz・P58 1T
export S=/tmp/claude-0/s/690987479085/scratchpad; B=$S/bf; export PATH=$S/venv/bin:$PATH OPENBLAS_NUM_THREADS=1 TMPD=$S
until grep -q p58t4 $B/gd.txt 2>/dev/null; do sleep 10; done
cd $S/wtq; cargo build --release > $B/relb.out 2>&1 || { echo buildfail >> $B/relT.txt; exit 1; }
rm -rf $S/libS; mkdir -p $S/libS; cp -r python $S/libS/; cp target/release/lib_core.so $S/libS/python/enomoto_solver/_core.cpython-313-x86_64-linux-gnu.so; echo build >> $B/relT.txt
sed "s#wtn#wtq#g; s#libN#libS#g" $B/ctN.sh > $B/ctS.sh; bash $B/ctS.sh > $B/ctS.txt 2>&1; echo ct >> $B/relT.txt
mkdir -p $B/sw3 $B/fzR; cd $S/wtn/analysis/control30_20261228
one() { [ $5 = - ] && W= || W=$5; ENOMOTO_MIP_THREADS=$4 PYTHONPATH=$S/$6/python timeout 1500 python3 fuzz_switch.py $2 $3 $W 2>/dev/null </dev/null | grep -a "^bad" > $S/bf/sw3/$1_$6_$3.txt; echo "$* rc=${PIPESTATUS[0]}" >> $S/bf/sw3/log.txt; }; export -f one
(for a in $(seq 26750 250 27750) $(seq 40000 250 47750); do echo w1 250 $a 1 --wide libS; done; for a in $(seq 50000 250 59750); do for v in libS libR; do echo w1 250 $a 1 --wide $v; done; done; for a in $(seq 5000 250 6750); do for v in libS libR; do echo n1 250 $a 1 - $v; done; done; for a in $(seq 41000 250 43750); do for v in libS libR; do echo w4 250 $a 4 --wide $v; done; done) | xargs -P 4 -L1 bash -c 'one "$@"' _
echo sw >> $B/relT.txt; cd /
two() { [ $1 = 0 ] && L=libR || L=libS; PYTHONPATH=$S/$L/python python3 $TMPD/wtn/analysis/midfuzz_20261225/wfz.py $2 $3 1000 $4 > $TMPD/bf/fzR/$1_$2_$4_$3.jsonl 2>/dev/null </dev/null; echo "$* rc=$?" >> $TMPD/bf/fzR/log.txt; }; export -f two
for a in 9310000 9311000 9340000 9341000; do for k in small wide; do for t in 1 4; do for v in 0 1; do echo $v $k $a $t; done; done; done; done | xargs -P 4 -L1 bash -c 'two "$@"' _
sed 's/fzU/fzR/g' $B/c_fzU.py > $B/c_fzR.py; python3 $B/c_fzR.py > $B/c_fzR.txt; echo fz >> $B/relT.txt
sed 's/^OFF=.*/OFF=dict(ENOMOTO_T_COEF_TIGHTEN_EXACT="0",ENOMOTO_T_FORCEQ_EXACT="0",ENOMOTO_T_SMALL_TERM_RELAX="0",ENOMOTO_T_MIP_LEAF_RECHECK="0")/' $B/path58k.py > $B/path58r.py; python3 $B/path58r.py $S/libS/python 4 > $B/path58r.txt 2>&1
echo end >> $B/relT.txt
