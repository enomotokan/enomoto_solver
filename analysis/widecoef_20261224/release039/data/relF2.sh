# 0.3.9 の候補 (libH = libF + 直し 14 (compsplit のループ)) の流し直し。P58 は相対ギャップを指定しないので道筋が変わらず、省く
export S=/tmp/claude-0/s/690987479085/scratchpad; B=$S/bf; export PATH=$S/venv/bin:$PATH OPENBLAS_NUM_THREADS=1 TMPD=$S; L=$B/relF2.txt; : > $L
cd $S/wtq; cargo build --release > $B/buildF2.txt 2>&1 || { echo buildNG >> $L; exit 1; }
rm -rf $S/libH; mkdir -p $S/libH; cp -r python $S/libH/; cp target/release/lib_core.so $S/libH/python/enomoto_solver/_core.cpython-313-x86_64-linux-gnu.so; echo build >> $L
sed 's/libS/libH/g' $B/ctS.sh > $B/ctH.sh; bash $B/ctH.sh > $B/ctH.txt 2>&1; echo ct >> $L
cd $B/lift; K="29720 25837 11518 27022 42688 43915 51234 51646 55096 76486 79987 60215 60917 62875 75049 76664 79904 82519 82669 83730 64476 85703 92489 76554 91822 96752"
for t in 1 4; do echo "## $t"; ENOMOTO_MIP_THREADS=$t PYTHONPATH=$S/libH/python python3 cb.py $K 2>/dev/null; ENOMOTO_MIP_THREADS=$t PYTHONPATH=$S/libH/python python3 cn.py 13478 17344 17539 6215 6524 2>/dev/null
for f in kumeu8 dualeq4; do echo "K $f $(PYTHONPATH=$S/libH/python python3 $B/k8.py $S/wtq/tests/data/lp_bugs/bigm_mip_$f.txt $t 2>/dev/null | tail -1)"; done; done > $B/knownH.txt; echo known >> $L
cd $S/wtq; PYTHONPATH=$S/libH/python timeout 3000 python3 -m pytest -q -p no:cacheprovider tests > $B/pytestH.txt 2>&1; echo pytest >> $L
mkdir -p $B/fzH; cp $B/fzY/0_*.jsonl $B/fzH/; cd /
two() { PYTHONPATH=$S/libH/python python3 $TMPD/wtn/analysis/midfuzz_20261225/wfz.py $2 $3 1000 $4 > $TMPD/bf/fzH/$1_$2_$4_$3.jsonl 2>/dev/null </dev/null; }; export -f two
for a in 9310000 9311000 9340000 9341000; do for k in small wide; do for t in 1 4; do echo 1 $k $a $t; done; done; done | xargs -P 4 -L1 bash -c 'two "$@"' _
sed 's/fzU/fzH/g' $B/c_fzU.py > $B/c_fzH.py; python3 $B/c_fzH.py > $B/c_fzH.txt 2>&1; echo fz >> $L
