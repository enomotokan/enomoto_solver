# 0.3.9 の候補 (libF = 0.3.8 + 直し 13) の一式: build → 試験 → 既知の誤答 → pytest → fuzz → P58 1T の道筋 ×1 → P58 4T の秒 ×1 → 生成器 → q1・q2 の道筋
export S=/tmp/claude-0/s/690987479085/scratchpad; B=$S/bf; export PATH=$S/venv/bin:$PATH OPENBLAS_NUM_THREADS=1 TMPD=$S; L=$B/relF.txt; : > $L
cd $S/wtq; cargo build --release > $B/buildF.txt 2>&1 || { echo buildNG >> $L; exit 1; }
rm -rf $S/libF; mkdir -p $S/libF; cp -r python $S/libF/; cp target/release/lib_core.so $S/libF/python/enomoto_solver/_core.cpython-313-x86_64-linux-gnu.so; echo build >> $L
sed 's/libS/libF/g' $B/ctS.sh > $B/ctF.sh; bash $B/ctF.sh > $B/ctF.txt 2>&1; echo ct >> $L
cd $B/lift; K="29720 25837 11518 27022 42688 43915 51234 51646 55096 76486 79987 60215 60917 62875 75049 76664 79904 82519 82669 83730 64476 85703 92489"
for t in 1 4; do echo "## $t"; ENOMOTO_MIP_THREADS=$t PYTHONPATH=$S/libF/python python3 cb.py $K 2>/dev/null; ENOMOTO_MIP_THREADS=$t PYTHONPATH=$S/libF/python python3 cn.py 13478 17344 17539 6215 6524 2>/dev/null
for f in kumeu8 dualeq4; do echo "K $f $(PYTHONPATH=$S/libF/python python3 $B/k8.py $S/wtq/tests/data/lp_bugs/bigm_mip_$f.txt $t 2>/dev/null | tail -1)"; done; done > $B/knownF.txt; echo known >> $L
cd $S/wtq; PYTHONPATH=$S/libF/python timeout 3000 python3 -m pytest -q -p no:cacheprovider tests > $B/pytestF.txt 2>&1; echo pytest >> $L
mkdir -p $B/fzF $B/sw8; cp $B/fzY/0_*.jsonl $B/fzF/; cd /
two() { PYTHONPATH=$S/libF/python python3 $TMPD/wtn/analysis/midfuzz_20261225/wfz.py $2 $3 1000 $4 > $TMPD/bf/fzF/$1_$2_$4_$3.jsonl 2>/dev/null </dev/null; echo "$* rc=$?" >> $TMPD/bf/fzF/log.txt; }; export -f two
for a in 9310000 9311000 9340000 9341000; do for k in small wide; do for t in 1 4; do echo 1 $k $a $t; done; done; done | xargs -P 4 -L1 bash -c 'two "$@"' _
sed 's/fzU/fzF/g' $B/c_fzU.py > $B/c_fzF.py; python3 $B/c_fzF.py > $B/c_fzF.txt 2>&1; echo fz >> $L
sed 's/ENOMOTO_T_MIP_TAB_CUT_AMP="0"/&,ENOMOTO_T_CUT_NOISE_FIN="0",ENOMOTO_T_LB_TINY_CAP="0",ENOMOTO_T_DUALEQ_INTROW="0",ENOMOTO_T_NORMROW_ULP="0"/' $B/path58y.py > $B/path58f.py
python3 $B/path58f.py $S/libF/python 4 > $B/path58f_x1.txt 2>&1; echo path >> $L
sed 's/libY/libF/g' $B/p58t39.py > $B/p58t39f.py; python3 $B/p58t39f.py $B/p58t39f_x1.jsonl > $B/p58t39f.out 2>&1; echo t4x1 >> $L
cd $S/wtn/analysis/control30_20261228
one() { [ $5 = - ] && W= || W=$5; ENOMOTO_MIP_THREADS=$4 PYTHONPATH=$S/$6/python timeout 1500 python3 fuzz_switch.py $2 $3 $W 2>/dev/null </dev/null | grep -a "^bad" > $S/bf/sw8/$1_$6_$3.txt; echo "$* rc=${PIPESTATUS[0]}" >> $S/bf/sw8/log.txt; }; export -f one
(for a in $(seq 60000 250 119750); do echo w1 250 $a 1 --wide libF; done; for a in $(seq 5000 250 24750); do echo n1 250 $a 1 - libF; done
 for a in $(seq 41000 250 43750) $(seq 60000 250 69750); do echo w4 250 $a 4 --wide libF; done; for a in $(seq 26750 250 59750); do echo w1 250 $a 1 --wide libF; done) | xargs -P 4 -L1 bash -c 'one "$@"' _
echo sw >> $L; cd /
for q in q1 q2; do CACHE=$B/c_$q python3 $B/path58f.py $S/libF/python 4 > $B/path58f_$q.txt 2>&1; echo path$q >> $L; done; echo end >> $L
