S=/tmp/claude-0/s/879952414304/scratchpad; export OPENBLAS_NUM_THREADS=1; cd /home/user/es_mg; O=$S/o38e
# 10 件で切れた残り
t(){ for v in v37b v38e; do PYTHONPATH=$S/$v/python ENOMOTO_MIP_REL_GAP=1e-9 ENOMOTO_MIP_THREADS=4 python3 scripts/lp_fuzz_wide.py $2 $1 mip > $O/u_${v}_$1.txt 2>&1; echo "REST $v $1 $(grep -a '^seed' $O/u_${v}_$1.txt | awk '{print $2":"$4}' | tr '\n' ' ')"; done; }
t 9108685 315; t 9126706 294; t 9129058 942
REST=$(cat $O/u_*.txt | grep -a '^seed' | awk '{print $2}')
SE="9101300 9104490 9107348 9108333 9109083 9109519 9112025 9118499 9121357 9121566 9123396 9124684 9125794 9126321 9129063 9108044 9108405 9109361 9111192 9118676 9121398 9122735 9123120 9126972 9128028 9122357 9118608 $REST"
SE=$(echo $SE | tr ' ' '\n' | sort -u)
cd /
for s in $SE; do grep -q "^$s " $S/w38/seeds.txt || echo "$s 0" >> $S/w38/seeds.txt; done
r(){ for v in v37b v38e; do PYTHONPATH=$S/$v/python timeout 1200 python3 $S/w38/rseed.py $1 $2 $3 2>/dev/null | grep -a '^RS' | sed "s/^/$v /"; done; }
for s in $SE; do r 1 1 $s; done > $O/rep6_1t.txt
for i in 1 2 3 4; do for s in $SE; do r 4 50 $s; done; done > $O/rep6_4t.txt
echo 1T; python3 $S/w38/agg.py < $O/rep6_1t.txt; echo 4T; python3 $S/w38/agg.py < $O/rep6_4t.txt
for w in wide_mip_3545 wide_mip_804; do for i in $(seq 10); do for v in v37b v38e; do echo "$v $(PYTHONPATH=$S/$v/python timeout 1200 python3 $S/w38/repro.py 4 200 $w 2>/dev/null | grep -a "^$w")"; done; done; done
echo END
