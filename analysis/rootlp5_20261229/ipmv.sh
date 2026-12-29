S=/tmp/claude-0/s/781328128300/scratchpad; p=$1; tag=$2; shift 2
env -i PATH=$PATH HOME=$HOME OPENBLAS_NUM_THREADS=1 PYTHONPATH=$S/v11/python ENOMOTO_DEBUG_IPM=1 ENOMOTO_DEBUG_CROSSOVER=1 "$@" timeout 250 python3 /home/user/enomoto_solver/analysis/rootlp_20261224/lpours.py $L/$p.mps 200 ipm_crossover > $S/iv_$p.$tag 2>&1
echo "$p $tag $(grep -c 'IPM t=' $S/iv_$p.$tag) $(grep -oE 'IPM end status=\w+ iters=\w+.*' $S/iv_$p.$tag | tail -1 | cut -c1-120) $(tail -1 $S/iv_$p.$tag | cut -c1-110)"
