# our.sh 問題.mps 秒 出力名 [環境変数...]: 当方を 1T で解き、ログを $S/o/ に
S=/tmp/claude-0/s/453630643649/scratchpad; m=$1; t=$2; o=$3; shift 3; mkdir -p $S/o
env PYTHONPATH=$S/w2/python OPENBLAS_NUM_THREADS=1 ENOMOTO_MIP_LOG=1 ENOMOTO_T_MIP_SEED=1 "$@" python3 $S/w2/scripts/run_miplib_benchmark.py --worker-ours $m --time-limit $t --threads 1 > $S/o/$o.log 2>&1
