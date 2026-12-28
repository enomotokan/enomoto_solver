cd $S/wtn/analysis/control30_20261228; : > $B/seed.txt
one() { echo "$1 $2 ${4:-n} $3 $(ENOMOTO_MIP_THREADS=$1 PYTHONPATH=$S/$3/python timeout 60 python3 fuzz_switch.py 1 $2 $4 2>/dev/null </dev/null | tail -1 | grep -o 'time.*' || echo time 60)" >> $B/seed.txt; }
for q in "4 61500 --wide" "4 60500 --wide" "1 24750" "1 24250" "1 24000" "1 68500 --wide" "1 67500 --wide"; do set -- $q; for s in $(seq $2 $(($2+249))); do one $1 $s libR $3; one $1 $s libH $3; done; done; echo end >> $B/seed.txt
