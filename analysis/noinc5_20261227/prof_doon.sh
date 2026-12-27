cd /; export OPENBLAS_NUM_THREADS=1 PYTHONPATH=/tmp/claude-0/s/626640800549/scratchpad/n6/python ENOMOTO_MIP_LOG=1 ENOMOTO_T_MIP_SEED=1 ENOMOTO_MIP_THREADS=1 ENOMOTO_MIP_ZEROSIDE=0
python3 /tmp/claude-0/s/626640800549/scratchpad/n6/scripts/run_miplib_benchmark.py --worker-ours /home/user/enomoto_solver/.miplib_cache/neos-2746589-doon.mps --time-limit 370 --threads 1 > /tmp/claude-0/s/626640800549/scratchpad/prof.log 2>&1 &
P=$!; T=$(date +%s); rm -f /tmp/claude-0/s/626640800549/scratchpad/bt.txt
while kill -0 $P 2>/dev/null; do e=$(($(date +%s)-T))
 if [ $e -gt 225 ]; then echo "=== $e" >> /tmp/claude-0/s/626640800549/scratchpad/bt.txt; gdb -p $P -batch -ex "thread apply all bt 45" 2>/dev/null | grep -E "^(#|Thread)" >> /tmp/claude-0/s/626640800549/scratchpad/bt.txt; fi; sleep 0.7; done
