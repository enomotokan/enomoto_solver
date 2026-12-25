# bp59.sh 版: bp59 を 4T の種 1〜20 で解き、17 以外の「最適」を数える
S=/tmp/claude-0/s/879952414304/scratchpad; export PYTHONPATH=$S/$1/python OPENBLAS_NUM_THREADS=1 ENOMOTO_MIP_THREADS=4
for s in $(seq ${2:-1} 20); do ENOMOTO_T_MIP_SEED=$s python3 /home/user/enomoto_solver/scripts/run_miplib_benchmark.py --worker-ours /home/user/es_mg/analysis/packalns_20261225/bp59.mps --time-limit ${TL:-120} --threads 4 2>/dev/null | grep '^{' | python3 -c "import json,sys; d=json.loads(sys.stdin.readline() or '{}'); print($s,d.get('status'),d.get('objective'),d.get('bound'),round(d.get('time',0),1))"; done
