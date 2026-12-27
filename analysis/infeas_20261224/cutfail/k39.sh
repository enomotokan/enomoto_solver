S=/tmp/claude-0/s/879952414304/scratchpad; export OPENBLAS_NUM_THREADS=1
python3 $S/compearly.py 20 $S/o39/comp20.jsonl 2>&1 | tail -30; echo "COMP_END $(date -u +%H:%M)"
python3 $S/path58_39.py 60; echo "P58_END $(date -u +%H:%M)"
cd /home/user/es_mg; CARGO_TARGET_DIR=/home/user/es_main/target cargo build --release --locked 2>&1 | grep -E "^error|Finished"
rm -rf /tmp/claude-0/s/879952414304/scratchpad/v39; mkdir -p $S/v39; cp -r python $S/v39/; cp /home/user/es_main/target/release/lib_core.so $S/v39/python/enomoto_solver/_core.cpython-313-x86_64-linux-gnu.so
PYTHONPATH=$S/v39/python python3 analysis/protoscreen_20261124/check_default.py > $S/o39/check_default.txt 2>&1; tail -8 $S/o39/check_default.txt
for s in 2 3 4; do (cd /; PYTHONPATH=$S/v39/python ENOMOTO_MIP_OBJUB=kcno ENOMOTO_T_MIP_SEED=$s ENOMOTO_MIP_THREADS=4 python3 $S/hb4/scripts/run_miplib_benchmark.py --worker-ours /home/user/enomoto_solver/.miplib_cache/dell.mps --time-limit 60 --threads 4 2>/dev/null | grep '^{' | tail -1 | grep -oE '"status": "[a-z_]*"'); done
echo "K39_END $(date -u +%H:%M)"
