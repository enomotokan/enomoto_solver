# 0.3.8 (libR) で、まだ解いていない同じ種の生成器を回す。候補の残り (relF.sh の sw) の後
export S=/tmp/claude-0/s/690987479085/scratchpad; B=$S/bf; export PATH=$S/venv/bin:$PATH OPENBLAS_NUM_THREADS=1; L=$B/relH.txt; : > $L
until grep -q "^sw" $B/relF.txt; do sleep 10; done; kill $(pgrep -f "^bash $B/relF.sh") 2>/dev/null; pkill -f "path58f.py $S/libF"
cd $S/wtn/analysis/control30_20261228
one() { [ $5 = - ] && W= || W=$5; ENOMOTO_MIP_THREADS=$4 PYTHONPATH=$S/$6/python timeout 1500 python3 fuzz_switch.py $2 $3 $W 2>/dev/null </dev/null | grep -a "^bad" > $S/bf/sw8/$1_$6_$3.txt; echo "$* rc=${PIPESTATUS[0]}" >> $S/bf/sw8/log.txt; }; export -f one
(for a in $(seq 87500 250 119750); do echo w1 250 $a 1 --wide libR; done; for a in $(seq 20000 250 24750); do echo n1 250 $a 1 - libR; done) | xargs -P 4 -L1 bash -c 'one "$@"' _
echo sw >> $L
