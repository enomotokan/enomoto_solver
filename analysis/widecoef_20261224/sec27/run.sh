# run.sh 札 種の始め 終わり スレッド 並列 [環境変数=値 ...]: 広い係数の MIP の fuzz を 100 種ずつ回し、誤りの行を集める
S=/tmp/claude-0/s/690987479085/scratchpad; T=$1 A=$2 B=$3 TH=$4 J=$5; shift 5
export PYTHONPATH=${LIB:-$S/libfa}/python OPENBLAS_NUM_THREADS=1 ENOMOTO_MIP_THREADS=$TH
seq $A 100 $((B-1)) | xargs -P $J -I{} env "$@" sh -c "python3 /home/user/enomoto_solver/scripts/lp_fuzz_wide.py 100 {} mip 2>/dev/null | grep -aE '^(seed|bad)' > $S/fa/${T}_{}.txt"
echo "$T $(cat $S/fa/${T}_*.txt | grep -c ^seed) 件 / $(ls $S/fa/${T}_*.txt | wc -l) 組 (終わった組 $(cat $S/fa/${T}_*.txt | grep -c ^bad)) $(date -u +%H:%M)"
