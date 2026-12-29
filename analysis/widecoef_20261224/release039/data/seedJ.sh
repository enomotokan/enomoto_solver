cd $S/wtn/analysis/control30_20261228; : > $B/seedJ.txt
one() { echo "$1 $2 ${4:-n} $3 $(ENOMOTO_MIP_THREADS=$1 PYTHONPATH=$S/$3/python timeout 60 python3 fuzz_switch.py 1 $2 $4 2>/dev/null </dev/null | tail -1 | grep -o 'time.*' || echo time 60)" >> $B/seedJ.txt; }
for q in "1 12000" "1 10000" "1 12250" "1 13500" "1 6250" "1 11750" "1 13000" "1 10500" "1 6500" "1 10250" "1 12500" "1 12750"; do set -- $q; for s in $(seq $2 $(($2+249))); do one $1 $s libR $3; one $1 $s libJ $3; done; done; echo end >> $B/seedJ.txt
