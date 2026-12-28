# rep54.sh 版 札の値 回数 種 出力
export OPENBLAS_NUM_THREADS=1 ENOMOTO_MIP_THREADS=4 ENOMOTO_MIP_REL_GAP=1e-9 ENOMOTO_T_ROWERR_GUARD=$2 PYTHONPATH=/tmp/claude-0/s/690987479085/scratchpad/$1/python
for k in 1 2 3 4; do python3 /tmp/claude-0/s/690987479085/scratchpad/wtn/analysis/dwagg_20261225/rep_smallcoef.py $3 $4 1 2>/dev/null | grep '^{"seed"' > $5.$k & done; wait
