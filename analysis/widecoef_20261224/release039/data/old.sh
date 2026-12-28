# 0.3.8 の伺いに載せた「残る誤答」の種を、P58 の秒の後に 0.3.8 と候補で解く (1T 1 回・4T 5 回)
S=/tmp/claude-0/s/690987479085/scratchpad; B=$S/bf; export OPENBLAS_NUM_THREADS=1; until grep -q "^t4x1" $B/relY2.txt; do sleep 10; done; cd /
K="76 9128028 9122310 9118676 639 650 807 2895 3048 3866 9030722 9040121 9108684 9126972 9102998 9103481 9108044 9122735 9129063 9129410 9129888 9129981 1438 1445 9126402 3301421 9078172 9122357 457 386 1505 9108949 9109519 9123120 9103045 9101300 9108405 9111192 3545 804 9118608"
for v in libR libY libM; do for t in 1 4 4 4 4 4; do for s in $K; do ENOMOTO_MIP_THREADS=$t PYTHONPATH=$S/$v/python timeout 120 $S/venv/bin/python3 $S/wtn/analysis/midfuzz_20261225/wone2.py wide $s 2>/dev/null </dev/null | grep '^{' | sed "s/^{/{\"v\": \"$v\", \"t\": $t, /"; done; done; done > $B/old.jsonl
echo old >> $B/relY2.txt
