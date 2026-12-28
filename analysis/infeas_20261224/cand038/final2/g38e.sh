S=/tmp/claude-0/s/879952414304/scratchpad; export OPENBLAS_NUM_THREADS=1; cd /
python3 $S/p44.py; echo P44_END
python3 $S/lp38/lpcmp.py $S/o38e/netlib4.jsonl 60 4 1 v37b v38e simplex,auto $S/lp38/netlib/mps/{dfl001,pilot,25fv47,greenbea,d2q06c}*; echo L4_END
python3 $S/lp38/lpcmp.py $S/o38e/netlib1.jsonl 120 1 1 v37b v38e auto $S/lp38/netlib/mps/*; echo L1_END
for i in $(seq 10); do for s in 9126402 9101300 1682 9122310; do for v in v37b v38d v38e; do PYTHONPATH=$S/$v/python python3 $S/w38/rseed.py 4 20 $s 2>/dev/null | grep -a '^RS' | sed "s/^/$v /"; done; done; done > $S/o38e/rep4.txt; python3 $S/w38/agg.py < $S/o38e/rep4.txt; echo REP4_END
