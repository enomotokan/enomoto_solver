# 最終の木 (libJ) で、まだ解いていない同じ種の塊を流す
export S=/tmp/claude-0/s/690987479085/scratchpad; B=$S/bf; export PATH=$S/venv/bin:$PATH OPENBLAS_NUM_THREADS=1
cd $S/wtn/analysis/control30_20261228
one() { [ $5 = - ] && W= || W=$5; ENOMOTO_MIP_THREADS=$4 PYTHONPATH=$S/$6/python timeout 1500 python3 fuzz_switch.py $2 $3 $W 2>/dev/null </dev/null | grep -a "^bad" > $S/bf/sw8/$1_$6_$3.txt; echo "$* rc=${PIPESTATUS[0]}" >> $S/bf/sw8/log.txt; }; export -f one
grep -v "^w4" $B/todoL.txt | xargs -P 4 -L1 bash -c 'one "$@"' _; grep "^w4" $B/todoL.txt | xargs -P 1 -L1 bash -c 'one "$@"' _; echo end > $B/relL.txt
