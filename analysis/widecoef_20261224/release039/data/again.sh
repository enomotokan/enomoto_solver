# 候補が長かった塊を、0.3.8 と候補を交互に 1 本ずつ (直列) 解き直す
export S=/tmp/claude-0/s/690987479085/scratchpad; B=$S/bf; export PATH=$S/venv/bin:$PATH OPENBLAS_NUM_THREADS=1; cd $S/wtn/analysis/control30_20261228
until grep -q "^sw" $B/relH.txt && grep -q end $B/re.txt; do sleep 5; done; : > $B/again.txt
while read t a w; do for v in libR libH; do echo "$t $a ${w:-n} $v $(ENOMOTO_MIP_THREADS=$t PYTHONPATH=$S/$v/python timeout 600 python3 fuzz_switch.py 250 $a $w 2>/dev/null </dev/null | tail -1)" >> $B/again.txt; done; done <<X
1 61000 --wide
1 61250 --wide
1 61500 --wide
1 61750 --wide
1 78250 --wide
1 78500 --wide
1 78750 --wide
1 74000 --wide
1 68500 --wide
1 67500 --wide
1 73750 --wide
1 70500 --wide
1 15500
1 19750
4 43000 --wide
4 61500 --wide
4 43500 --wide
4 42750 --wide
4 62750 --wide
4 60500 --wide
4 41250 --wide
X
echo end >> $B/again.txt
