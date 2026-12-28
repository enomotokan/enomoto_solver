export S=/tmp/claude-0/s/690987479085/scratchpad; B=$S/bf; export PATH=$S/venv/bin:$PATH OPENBLAS_NUM_THREADS=1 TMPD=$S
bash $B/ctN.sh > $B/ctN.txt 2>&1; echo ct >> $B/allT.txt
cd $S/wtn/analysis/control30_20261228
one() { [ $5 = - ] && W= || W=$5; ENOMOTO_MIP_THREADS=$4 PYTHONPATH=$S/$6/python timeout 1500 python3 fuzz_switch.py $2 $3 $W 2>/dev/null </dev/null | grep -a "^bad" > $S/bf/sw2/$1_$6_$3.txt; echo "$* rc=${PIPESTATUS[0]}" >> $S/bf/sw2/log.txt; }; export -f one
(for a in $(seq 26750 250 27750) $(seq 40000 250 47750); do for v in libN libR; do echo w1 250 $a 1 --wide $v; done; done; for a in $(seq 5000 250 6750); do echo n1 250 $a 1 - libN; done; for a in $(seq 41000 250 42750); do echo w4 250 $a 4 --wide libN; done) | xargs -P 4 -L1 bash -c 'one "$@"' _
echo sw >> $B/allT.txt; cd /
export PYTHONPATH=$S/libN/python
two() { python3 $TMPD/wtn/analysis/midfuzz_20261225/wfz.py $2 $3 1000 $4 > $TMPD/bf/fzU/$1_$2_$4_$3.jsonl 2>/dev/null </dev/null; echo "$* rc=$?" >> $TMPD/bf/fzU/log.txt; }; export -f two
for a in 9310000 9311000 9340000 9341000; do for k in small wide; do for t in 1 4; do echo 1 $k $a $t; done; done; done | xargs -P 4 -L1 bash -c 'two "$@"' _
for a in 9310000 9311000 9340000 9341000; do for k in small wide; do for t in 1 4; do cp $B/fzS/1_${k}_${t}_$a.jsonl $B/fzU/0_${k}_${t}_$a.jsonl; done; done; done
sed 's/fzQ/fzU/g' $B/c_fzQ.py > $B/c_fzU.py; python3 $B/c_fzU.py > $B/c_fzU.txt; echo fz >> $B/allT.txt
sed 's/^OFF=.*/OFF=dict(ENOMOTO_T_FORCEQ_EXACT="0")/' $B/path58k.py > $B/path58t.py; python3 $B/path58t.py $S/libN/python 4 > $B/path58t.txt 2>&1
echo end >> $B/allT.txt
