# 0.3.9 の候補 (libJ = libF + 直し 14・15 (INT_SNAP)) の流し直し。P58 は相対ギャップを指定しないので道筋が変わらず、省く
export S=/tmp/claude-0/s/690987479085/scratchpad; B=$S/bf; export PATH=$S/venv/bin:$PATH OPENBLAS_NUM_THREADS=1 TMPD=$S; L=$B/relJ.txt; : > $L
cd $S/wtq; cargo build --release > $B/buildJ.txt 2>&1 || { echo buildNG >> $L; exit 1; }
rm -rf $S/libJ; mkdir -p $S/libJ; cp -r python $S/libJ/; cp target/release/lib_core.so $S/libJ/python/enomoto_solver/_core.cpython-313-x86_64-linux-gnu.so; echo build >> $L
sed 's/libS/libJ/g' $B/ctS.sh > $B/ctJ.sh; bash $B/ctJ.sh > $B/ctJ.txt 2>&1; echo ct >> $L
cd $B/lift; K="29720 25837 11518 27022 42688 43915 51234 51646 55096 76486 79987 60215 60917 62875 75049 76664 79904 82519 82669 83730 64476 85703 92489 76554 91822 96752 67693"
for t in 1 4; do echo "## $t"; ENOMOTO_MIP_THREADS=$t PYTHONPATH=$S/libJ/python python3 cb.py $K 2>/dev/null; ENOMOTO_MIP_THREADS=$t PYTHONPATH=$S/libJ/python python3 cn.py 13478 17344 17539 6215 6524 2>/dev/null
for f in kumeu8 dualeq4 forcing5 snap2140; do echo "K $f $(PYTHONPATH=$S/libJ/python python3 $B/k8.py $S/wtq/tests/data/lp_bugs/bigm_mip_$f.txt $t 2>/dev/null | tail -1)"; done; done > $B/knownJ.txt; echo known >> $L
cd $S/wtq; PYTHONPATH=$S/libJ/python timeout 3000 python3 -m pytest -q -p no:cacheprovider tests > $B/pytestJ.txt 2>&1; echo pytest >> $L
mkdir -p $B/fzJ; cp $B/fzY/0_*.jsonl $B/fzJ/; cd /
two() { PYTHONPATH=$S/libJ/python python3 $TMPD/wtn/analysis/midfuzz_20261225/wfz.py $2 $3 1000 $4 > $TMPD/bf/fzJ/$1_$2_$4_$3.jsonl 2>/dev/null </dev/null; }; export -f two
for a in 9310000 9311000 9340000 9341000; do for k in small wide; do for t in 1 4; do echo 1 $k $a $t; done; done; done | xargs -P 4 -L1 bash -c 'two "$@"' _
sed 's/fzU/fzJ/g' $B/c_fzU.py > $B/c_fzJ.py; python3 $B/c_fzJ.py > $B/c_fzJ.txt 2>&1; echo fz >> $L
for t in 1 4; do echo "${t}T $(PYTHONPATH=$S/libJ/python python3 $B/snapfuzz.py 8000 100000 $t 2>&1 | grep -a "^結果\|Error" | tail -1)"; done > $B/snapJ.txt; for f in snap_299999 snap_100000 snap_50000; do for t in 1 4; do echo "$f ${t}T $(PYTHONPATH=$S/libJ/python python3 $B/k8.py $B/$f.txt $t 2>/dev/null | tail -1)"; done; done >> $B/snapJ.txt; echo snap >> $L
cd $S/wtn/analysis/control30_20261228
one() { [ $5 = - ] && W= || W=$5; ENOMOTO_MIP_THREADS=$4 PYTHONPATH=$S/$6/python timeout 1500 python3 fuzz_switch.py $2 $3 $W 2>/dev/null </dev/null | grep -a "^bad" > $S/bf/sw8/$1_$6_$3.txt; echo "$* rc=${PIPESTATUS[0]}" >> $S/bf/sw8/log.txt; }; export -f one
(for a in $(seq 5000 250 24750); do echo n1 250 $a 1 - libJ; done; for a in $(seq 100000 250 119750); do echo w1 250 $a 1 --wide libJ; done) | xargs -P 4 -L1 bash -c 'one "$@"' _; echo sw >> $L; cd /
python3 $B/pathJ.py > $B/pathJ.txt 2>&1; echo path >> $L
