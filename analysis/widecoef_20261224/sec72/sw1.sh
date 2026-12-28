S=/tmp/claude-0/s/690987479085/scratchpad; export PATH=$S/venv/bin:$PATH OPENBLAS_NUM_THREADS=1 PYTHONPATH=$S/libN/python; cd $S/wtn/analysis/control30_20261228
# 引数: 印 件数 始め 本数 (--wide か -) 切る札 (0/1)
one() { [ $5 = - ] && W= || W=$5; [ $6 = 1 ] && export ENOMOTO_T_COEF_TIGHTEN_EXACT=0; ENOMOTO_MIP_THREADS=$4 python3 fuzz_switch.py $2 $3 $W 2>/dev/null | grep "^bad" > $S/bf/sw/$1_$3.txt; echo "$* rc=${PIPESTATUS[0]}" >> $S/bf/sw/log.txt; }; export -f one; export S
(for a in $(seq 25000 1000 29000) $(seq 0 1000 9000) $(seq 20000 1000 24000); do echo w1 1000 $a 1 --wide 0; done; for a in $(seq 25000 1000 29000); do echo w1off 1000 $a 1 --wide 1; done; for a in $(seq 0 1000 4000); do echo n1 1000 $a 1 - 0; done; for a in 25750 29500 26000 26250; do echo w4 250 $a 4 --wide 0; done) | while read l; do set -- $l; grep -q "^$1 $2 $3 .*rc=0" $S/bf/sw/log.txt || echo $l; done | xargs -P 4 -L1 bash -c 'one "$@"' _
echo end >> $S/bf/sw/log.txt
