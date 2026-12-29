# 先端 + 5 つの直し (libG3) の検査: 試験 → 既知の誤答 → fuzz → 小さい生成器 → P58 4T (札の切/入、直列) → P58 1T の道筋
export S=/tmp/claude-0/s/690987479085/scratchpad; export B=$S/bf; export PATH=$S/venv/bin:$PATH OPENBLAS_NUM_THREADS=1 TMPD=$S; L=$B/relG3.txt; : > $L
cd $S/wtn; nice cargo build --release > $B/buildG3.txt 2>&1 || { echo buildNG >> $L; exit 1; }
rm -rf $S/libG3; mkdir -p $S/libG3; cp -r python $S/libG3/; cp target/release/lib_core.so $S/libG3/python/enomoto_solver/_core.cpython-313-x86_64-linux-gnu.so; echo build >> $L
bash $B/ctM3.sh > $B/ctG3.txt 2>&1; echo ct >> $L
cd $B/lift; K="29720 25837 11518 27022 42688 43915 51234 51646 55096 76486 79987 60215 60917 62875 75049 76664 79904 82519 82669 83730 64476 85703 92489 76554 91822 96752 67693"
for t in 1 4; do echo "## $t"; ENOMOTO_MIP_THREADS=$t PYTHONPATH=$S/libG3/python python3 cb.py $K 2>/dev/null; ENOMOTO_MIP_THREADS=$t PYTHONPATH=$S/libG3/python python3 cn.py 13478 17344 17539 6215 6524 15539 23967 2>/dev/null
for f in kumeu8 dualeq4 forcing5 snap2140; do echo "K $f $(PYTHONPATH=$S/libG3/python python3 $B/k8.py $S/wtq/tests/data/lp_bugs/bigm_mip_$f.txt $t 2>/dev/null | tail -1)"; done; done > $B/knownG3.txt; echo known >> $L
rm -rf $B/fzG3; mkdir -p $B/fzG3; cp $B/fzY/0_*.jsonl $B/fzG3/; cd /
two() { PYTHONPATH=$S/libG3/python python3 $TMPD/wtn/analysis/midfuzz_20261225/wfz.py $2 $3 1000 $4 > $TMPD/bf/fzG3/$1_$2_$4_$3.jsonl 2>/dev/null </dev/null; }; export -f two
for a in 9310000 9311000 9340000 9341000; do for k in small wide; do for t in 1 4; do echo 1 $k $a $t; done; done; done | xargs -P 4 -L1 bash -c 'two "$@"' _
cd $B; sed 's/fzcJ/fzG3/g; s/libJ/libG3/g' exJ8.py > exG3.py; for k in small wide; do PYTHONPATH=$S/libG3/python timeout 900 python3 exG3.py $k > exG3_$k.txt 2>&1; done; cd /; echo fz >> $L
for t in 1 4; do echo "snap ${t}T $(PYTHONPATH=$S/libG3/python python3 $B/snapfuzz.py 4000 100000 $t 2>&1 | grep -a "^結果\|Error" | tail -1)"; echo "force ${t}T $(PYTHONPATH=$S/libG3/python python3 $B/forcefuzz.py 4000 10000 $t 2>&1 | grep -a "^結果\|Error" | tail -1)"; done > $B/snapG3.txt; echo snap >> $L
O='OFF=dict(ENOMOTO_T_SMALL_TERM_ALL="0",ENOMOTO_T_MIP_TAB_CUT_AMP="0",ENOMOTO_T_CUT_NOISE_FIN="0",ENOMOTO_T_LB_TINY_CAP="0")'
sed "s/^OFF=.*/$O/" $B/p58t4b.py > $B/p58t4g.py; rm -f $B/p58t4g3.jsonl; python3 $B/p58t4g.py $S/libG3/python $B/p58t4g3.jsonl > $B/p58t4g3.out 2>&1; echo t4 >> $L
sed "s/^OFF=.*/$O/" $B/path58k.py > $B/path58g.py; python3 $B/path58g.py $S/libG3/python 4 > $B/path58g3.txt 2>&1; echo path >> $L; echo end >> $L
