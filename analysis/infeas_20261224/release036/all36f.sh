S=/tmp/claude-0/s/879952414304/scratchpad; O=$S/o36; export OPENBLAS_NUM_THREADS=1; unset PYTHONPATH
cd $S/r36; rm -rf $S/dist_036; MATURIN_ARGS="--features pyo3/abi3-py39" PY=python3.13 OUT=$S/dist_036 bash scripts/build_dist_wheel.sh > $O/wheel.log 2>&1; echo "wheel rc=$? mismatch $(grep -c 'hash mismatch' $O/wheel.log)"; ls -la $S/dist_036; sha256sum $S/dist_036/*; git status --short | head -3; echo WHEEL_END
bash $S/wtest36.sh > $O/wtest.txt 2>&1; cat $O/wtest.txt; echo WTEST_END
python3 $S/r36w/path58.py 60; echo PATH_END
W=/home/user/enomoto_solver
for p in neos8 physiciansched6-2; do for s in 1 2 3 4 5 6 7 8 9 10; do for v in v35f v36b; do echo "$p $s $v $(cd /; PYTHONPATH=$S/$v/python ENOMOTO_MIP_THREADS=4 ENOMOTO_T_MIP_SEED=$s python3 $S/hb4/scripts/run_miplib_benchmark.py --worker-ours $W/.miplib_cache/$p.mps --time-limit 120 --threads 4 2>/dev/null | grep '^{' | tail -1 | python3 -c 'import json,sys;d=json.loads(sys.stdin.read() or "{}");print({k:d.get(k) for k in("status","objective","bound","nodes","time")})')"; done; done; done; echo PAIR_END
for t in 1 4; do for v in v35f v36b; do echo "smallcoef $v ${t}T $(PYTHONPATH=$S/$v/python ENOMOTO_MIP_THREADS=$t ENOMOTO_MIP_REL_GAP=1e-9 python3 /home/user/es_mg/analysis/highsfix_20261211/fuzz_smallcoef.py 2000 0 5 2>/dev/null | grep -aE '^BAD|^bad' | awk '/^BAD/{printf $2" "} /^bad/{print}')"; done; done; echo SC_END
