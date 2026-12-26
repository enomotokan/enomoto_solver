# one35.sh 版 スレッド 問題 印字の出力: P58 の 1 問を t35.py と同じ形で (印字を残す)
S=/tmp/claude-0/s/690987479085/scratchpad; R=/home/user/enomoto_solver; cd /
PYTHONPATH=$S/$1/python OPENBLAS_NUM_THREADS=1 ENOMOTO_MIP_THREADS=$2 ENOMOTO_MIP_LOG=1 python3 $R/scripts/run_miplib_benchmark.py --worker-ours $R/.miplib_cache/$3.mps --time-limit 60 --threads $2 2>$4 | tail -1 | cut -c1-300
