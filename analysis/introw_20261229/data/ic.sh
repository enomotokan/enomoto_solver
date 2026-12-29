S=/tmp/claude-0/s/336656082733/scratchpad; v=$1 p=$2
o=$(PYTHONPATH=$S/$v OPENBLAS_NUM_THREADS=1 OPENBLAS_CORETYPE=Haswell ENOMOTO_MIP_THREADS=1 ENOMOTO_T_MIP_SEED=1 timeout 1500 valgrind --tool=cachegrind --cache-sim=no --cachegrind-out-file=/dev/null python3 /home/user/enomoto_solver/scripts/run_miplib_benchmark.py --worker-ours $S/mps/$p.mps --time-limit 1400 --threads 1 2>$S/ic_${v}_$p.err)
echo "$p $v $(grep 'I *refs' $S/ic_${v}_$p.err | sed 's/.*refs: *//') $(echo "$o" | grep -o '"nodes": [0-9]*\|"objective": [-0-9.e]*' | tr '\n' ' ')"
