# 0.3.9 の候補 (libY): 公開の前に要るもの (残りの既知の誤答 → pytest → fuzz → P58 1T の道筋 ×1 → P58 4T の秒 ×1) を先に、残り (q1・q2・生成器の新しい種・先端の直しの秒) を後に
export S=/tmp/claude-0/s/690987479085/scratchpad; B=$S/bf; export PATH=$S/venv/bin:$PATH OPENBLAS_NUM_THREADS=1 TMPD=$S; L=$B/relY2.txt
cd $B/lift; for t in 1 4; do echo "## $t"; ENOMOTO_MIP_THREADS=$t PYTHONPATH=$S/libY/python python3 cn.py 13478 17344 17539 6215 6524 2>/dev/null; done > $B/knownYn.txt; echo known2 >> $L
cd $S/wtq; PYTHONPATH=$S/libY/python timeout 3000 python3 -m pytest -q -p no:cacheprovider tests > $B/pytestY.txt 2>&1; echo pytest >> $L
mkdir -p $B/fzY; cd /
two() { V=(libR libY libN libM); PYTHONPATH=$S/${V[$1]}/python python3 $TMPD/wtn/analysis/midfuzz_20261225/wfz.py $2 $3 1000 $4 > $TMPD/bf/fzY/$1_$2_$4_$3.jsonl 2>/dev/null </dev/null; echo "$* rc=$?" >> $TMPD/bf/fzY/log.txt; }; export -f two
for a in 9310000 9311000 9340000 9341000; do for k in small wide; do for t in 1 4; do for v in 0 1; do echo $v $k $a $t; done; done; done; done | xargs -P 4 -L1 bash -c 'two "$@"' _
sed 's/fzU/fzY/g' $B/c_fzU.py > $B/c_fzY.py; python3 $B/c_fzY.py > $B/c_fzY.txt 2>&1; echo fz >> $L
sed 's/^OFF=.*/OFF=dict(ENOMOTO_T_COEF_TIGHTEN_EXACT="0",ENOMOTO_T_FORCEQ_EXACT="0",ENOMOTO_T_SMALL_TERM_RELAX="0",ENOMOTO_T_MIP_LEAF_RECHECK="0",ENOMOTO_T_MIP_PRBLAST_SCOPE="0",ENOMOTO_T_SMALL_TERM_ALL="0",ENOMOTO_T_MIP_TAB_CUT_AMP="0")/' $B/path58k.py > $B/path58y.py
python3 $B/path58y.py $S/libY/python 4 > $B/path58y_x1.txt 2>&1; echo pathY >> $L
sed 's/libW/libY/g' $B/p58t38.py > $B/p58t39.py
python3 $B/p58t39.py $B/p58t39_x1.jsonl > $B/p58t39.out 2>&1; echo t4x1 >> $L
mkdir -p $B/sw7 $B/fzY; cd $S/wtn/analysis/control30_20261228
one() { [ $5 = - ] && W= || W=$5; ENOMOTO_MIP_THREADS=$4 PYTHONPATH=$S/$6/python timeout 1500 python3 fuzz_switch.py $2 $3 $W 2>/dev/null </dev/null | grep -a "^bad" > $S/bf/sw7/$1_$6_$3.txt; echo "$* rc=${PIPESTATUS[0]}" >> $S/bf/sw7/log.txt; }; export -f one
(for a in $(seq 60000 250 99750); do echo w1 250 $a 1 --wide libY; done
 for a in $(seq 5000 250 6750) $(seq 10000 250 24750); do echo n1 250 $a 1 - libY; done
 for a in $(seq 41000 250 43750) $(seq 60000 250 62750); do echo w4 250 $a 4 --wide libY; done
 for a in $(seq 26750 250 27750) $(seq 40000 250 47750) $(seq 50000 250 59750); do echo w1 250 $a 1 --wide libY; done
 for a in $(seq 87500 250 99750); do echo w1 250 $a 1 --wide libR; done
 for a in $(seq 20000 250 24750); do echo n1 250 $a 1 - libR; done) | xargs -P 4 -L1 bash -c 'one "$@"' _
echo sw >> $L; cd /
python3 $B/p58t39.py $B/p58t39_q1.jsonl $B/c_q1 >> $B/p58t39.out 2>&1; echo t4q1 >> $L
for q in q1 q2; do CACHE=$B/c_$q python3 $B/path58y.py $S/libY/python 4 > $B/path58y_$q.txt 2>&1; echo pathY$q >> $L; done
for a in 9310000 9311000 9340000 9341000; do for k in small wide; do for t in 1 4; do for v in 2 3; do echo $v $k $a $t; done; done; done; done | xargs -P 4 -L1 bash -c 'two "$@"' _
sed 's/fzU/fzY/g; s/L(0,k,t),L(1,k,t)/L(2,k,t),L(3,k,t)/' $B/c_fzU.py > $B/c_fzM.py; python3 $B/c_fzM.py > $B/c_fzM.txt 2>&1; echo fz >> $L
sed 's/^OFF=.*/OFF=dict(ENOMOTO_T_SMALL_TERM_ALL="0",ENOMOTO_T_MIP_TAB_CUT_AMP="0")/' $B/p58t4b.py > $B/p58t4m.py; python3 $B/p58t4m.py $S/libM/python $B/p58t4m.jsonl > $B/p58t4m.out 2>&1; echo t4M >> $L
echo end >> $L
