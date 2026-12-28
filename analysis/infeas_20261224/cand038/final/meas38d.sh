S=/tmp/claude-0/s/879952414304/scratchpad; export OPENBLAS_NUM_THREADS=1; cd /
python3 $S/path58_38d.py 60; echo P58_END
for tl in 41 40; do for s in 4 2 1 6 3 5; do for v in v37b v38d; do f=$S/o38d/tur/q_${v}_${tl}_$s.err
env PYTHONPATH=$S/$v/python ENOMOTO_MIP_LOG=1 ENOMOTO_MIP_THREADS=4 ENOMOTO_T_MIP_SEED=$s python3 $S/hb4/scripts/run_miplib_benchmark.py --worker-ours /home/user/enomoto_solver/.miplib_cache/neos-3555904-turama.mps --time-limit $tl --threads 4 2>$f | grep '^{' | tail -1 | python3 -c "import json,sys;d=json.loads(sys.stdin.read() or '{}');print('$v 種 $s 上限 $tl',d.get('status'),round(d.get('time',0),2),d.get('objective'),end=' ')"
grep -a 'FJ problem (FJ_P3): rows' $f | grep -v PRECHAIN | grep -oE '\([0-9.]+s.*' | tr '\n' ' '; echo; done; done; done; echo TUR_END
python3 $S/lp38/lpcmp.py $S/o38d/netlib1.jsonl 120 1 1 v37b v38d simplex,auto $S/lp38/netlib/mps/*; echo NL_END
