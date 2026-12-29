# within_opposite (PROP_CROSS_ROUND) の切/入: fuzz 16000 問 × 2、小さい生成器
export S=/tmp/claude-0/s/690987479085/scratchpad; export B=$S/bf; export PATH=$S/venv/bin:$PATH OPENBLAS_NUM_THREADS=1 TMPD=$S PYTHONPATH=$S/libN/python; L=$B/relN.txt; : > $L
rm -rf $B/fzN; mkdir -p $B/fzN; cd /
two() { [ $1 = 0 ] && export WFZ_ENV="ENOMOTO_T_AXPY_NEGLIGIBLE_FINE=0"; nice python3 $TMPD/wtn/analysis/midfuzz_20261225/wfz.py $2 $3 1000 $4 > $TMPD/bf/fzN/$1_$2_$4_$3.jsonl 2>/dev/null </dev/null; echo "$* rc=$?" >> $TMPD/bf/relN.txt; }; export -f two
for a in 9310000 9311000 9340000 9341000; do for k in small wide; do for t in 1 4; do for g in 0 1; do echo $g $k $a $t; done; done; done; done | xargs -P 3 -L1 bash -c 'two "$@"' _
echo fz >> $L
for t in 1 4; do echo "snap ${t}T $(nice python3 $B/snapfuzz.py 4000 100000 $t 2>&1 | grep -a "^結果\|Error" | tail -1)"; echo "force ${t}T $(nice python3 $B/forcefuzz.py 4000 10000 $t 2>&1 | grep -a "^結果\|Error" | tail -1)"; done > $B/snapN.txt; echo end >> $L
