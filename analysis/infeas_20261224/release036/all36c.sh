S=/tmp/claude-0/s/879952414304/scratchpad; O=$S/o36; export OPENBLAS_NUM_THREADS=1 PYTHONPATH=$S/v36b/python; cd $S/r36w
for k in 0 1500; do python3 fuzz_expr.py $k $((k+1500)) 4 & done; wait
for t in 1 4; do for f in roundoff:3000 unitcoef:1500; do echo "${f%:*} ${t}T $(ENOMOTO_MIP_THREADS=$t ENOMOTO_MIP_REL_GAP=1e-9 python3 /home/user/es_mg/scripts/mip_fuzz_${f%:*}.py ${f#*:} 0 2>/dev/null | tail -1 | cut -c1-160)" & done; wait; done
for v in v35f v36b; do echo "roundoff500 $v $(PYTHONPATH=$S/$v/python ENOMOTO_MIP_THREADS=1 ENOMOTO_MIP_REL_GAP=1e-9 python3 /home/user/es_mg/scripts/mip_fuzz_roundoff.py 3000 0 2>/dev/null | tail -1 | cut -c1-160)" & done; wait
python3 $S/r36/scripts/mip_fuzz_tailbits.py 0 5000 1 & python3 $S/r36/scripts/mip_fuzz_tailbits.py 5000 7000 4 & wait
cd /home/user/es_mg
for a in auto simplex ipm_crossover interior; do echo "lp $a $(python3 scripts/lp_fuzz_vs_highs.py 1000 $a 2>/dev/null | grep -a ^bad | cut -c1-160)" & done; wait
python3 scripts/lp_fuzz_wide.py 3000 0 lp 2>/dev/null | tail -1 | cut -c1-150
sed "s#/v36/python#/v36b/python#" $O/fuzzall.py > $O/fuzzallb.py
for t in 1 4; do python3 $O/fuzzallb.py $t 300 > $O/allb_$t.txt 2>&1; echo "fuzzall ${t}T 誤り 0 の本数 $(grep -ac 'bad 0' $O/allb_$t.txt)、誤りか異常 $(grep -aEc 'bad [1-9]|rc=[1-9]' $O/allb_$t.txt)"; done
for t in 1 4; do echo "smallcoef ${t}T $(ENOMOTO_MIP_THREADS=$t ENOMOTO_MIP_REL_GAP=1e-9 python3 analysis/highsfix_20261211/fuzz_smallcoef.py 2000 0 5 2>/dev/null | grep -aE '^BAD|^bad' | awk '/^BAD/{printf $2" "} /^bad/{print}')"; done
echo FUZZC_END
cd $S/r36; unset PYTHONPATH; MATURIN_ARGS="--features pyo3/abi3-py39" PY=python3.13 OUT=$S/dist_036 bash scripts/build_dist_wheel.sh > $O/wheel.log 2>&1; echo "wheel rc=$? mismatch $(grep -c 'hash mismatch' $O/wheel.log)"; ls -la $S/dist_036; git status --short | head -3
bash $S/wtest36.sh > $O/wtest.txt 2>&1; echo WTEST_END
python3 $S/r36w/path58.py 60; echo PATH_END
