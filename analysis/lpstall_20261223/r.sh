# r.sh 名前 mps 秒 [環境...]
S=/tmp/claude-0/s/082379781701/scratchpad; n=$1; f=$2; t=$3; shift 3
env PYTHONPATH=/home/user/es_x/python OPENBLAS_NUM_THREADS=1 ENOMOTO_MIP_LOG=1 ENOMOTO_T_MIP_SEED=1 ENOMOTO_MIP_THREADS=1 ENOMOTO_MIP_DEBUG_AS_SUBMIP=1 ENOMOTO_MIP_NODE_LIMIT=1 "$@" python3 /home/user/es_x/scripts/run_miplib_benchmark.py --worker-ours $S/dump/$f.mps --time-limit $t --threads 1 > $S/lp/$n.log 2>&1
echo "$n | $(grep -aE 'root LP [0-9s]' $S/lp/$n.log | head -1 | cut -c1-90) | $(grep -a 'RANGECHK: dual' $S/lp/$n.log | grep -oE 'iterations [0-9]+ \(polish calls [0-9]+, polish iterations [0-9]+')"
