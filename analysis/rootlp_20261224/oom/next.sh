cd /home/user/enomoto_solver; S=/tmp/claude-0/s/696821459100/scratchpad; D=analysis/rootlp_20261224; mkdir -p $S/cnt13
# 1. 13 問の数え (秒は使わないので 2 本並列、根の LP に入ったら止めてよいが 150 秒で切る)
python3 -c "import json;print('\n'.join(json.load(open('$D/heavy20_todo.json'))))" | xargs -P2 -I{} sh -c 'ls .miplib_cache/{}.mps >/dev/null 2>&1 || python3 -c "import sys;sys.path.insert(0,\"scripts\");import run_miplib_benchmark as rb,pathlib;rb.fetch(\"{}\",pathlib.Path(\".miplib_cache\"))"; env ENOMOTO_MIP_ROOTLP_CRASH=1 ENOMOTO_MIP_LOG=1 ENOMOTO_T_MIP_SEED=1 ENOMOTO_MIP_THREADS=1 OPENBLAS_NUM_THREADS=1 PYTHONPATH='$S'/wt2/python python3 scripts/run_miplib_benchmark.py --worker-ours .miplib_cache/{}.mps --time-limit 150 --threads 1 > '$S'/cnt13/{}.out 2> '$S'/cnt13/{}.err'
for p in $(python3 -c "import json;print(*json.load(open('$D/heavy20_todo.json')))"); do echo "$p | $(grep -m1 'ROOTLP_CRASH:' $S/cnt13/$p.err | cut -c1-150) | $(grep -m1 'root LP size' $S/cnt13/$p.err | cut -c1-90) | $(grep -m1 'solving the root LP' $S/cnt13/$p.err) | $(cut -c1-60 $S/cnt13/$p.out | tail -1)"; done | tee $D/cnt13.txt
# 2. neos-873061 4T: t + ol 3 本、再スタートなしの既定 3 本
python3 analysis/lcgol_20261224/run_ab.py $D/jobs_neos.json $D/res_neos.jsonl $S/wt2
# 3. POLISH_ROOT との組み合わせ 1T 10 本
python3 analysis/lcgol_20261224/run_ab.py $D/jobs_pol.json $D/res_pol.jsonl $S/wt2
