S=/tmp/claude-0/s/879952414304/scratchpad; export OPENBLAS_NUM_THREADS=1; cd /
r(){ for i in $(seq $2); do for v in v37b v38e; do PYTHONPATH=$S/$v/python timeout 1200 python3 $S/w38/rseed.py 4 $3 $1 2>/dev/null | grep -a '^RS' | sed "s/^/$v /"; done; done; }
{ r 9126402 20 100; r 3545 10 200; r 804 10 200; r 1445 10 50; r 9103045 10 50; r 386 5 60; r 1438 5 40; r 457 5 40; r 76 5 10; } > $S/o38e/rep5.txt; python3 $S/w38/agg.py < $S/o38e/rep5.txt; echo REP5_END
cd /home/user/es_mg; O=$S/o38e
for k in $(seq 0 9); do for v in v37b v38e; do PYTHONPATH=$S/$v/python ENOMOTO_MIP_REL_GAP=1e-9 ENOMOTO_MIP_THREADS=4 python3 scripts/lp_fuzz_wide.py 3000 $((9100000+k*3000)) mip > $O/t_${v}_$k.txt 2>&1 & done; wait
for v in v37b v38e; do echo "$v $k $(tail -1 $O/t_${v}_$k.txt | cut -c1-90) 種 $(grep -a '^seed' $O/t_${v}_$k.txt | awk '{print $2":"$4}' | tr '\n' ' ')"; done; done; echo W30_END
