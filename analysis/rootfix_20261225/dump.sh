#!/bin/bash
# 机上用の LP の書き出し: bash dump.sh 問題 U 出力先
p=$1; U=$2; o=$3/$p; mkdir -p $o; R=$(cd $(dirname $0)/../..; pwd)
for v in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $v; done
OPENBLAS_NUM_THREADS=1 ENOMOTO_T_MIP_SEED=1 ENOMOTO_MIP_THREADS=1 ENOMOTO_MIP_NODE_LIMIT=1 ENOMOTO_MIP_CUTOFF=$U ENOMOTO_MIP_CUTOFF_USER_TREE=1 \
 ENOMOTO_MIP_DEBUG_DUMP_CUT_LP=$o ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED=$o/pre.mps ENOMOTO_MIP_ROOTRESTART2=0 ENOMOTO_MIP_NO_RESTART=1 PYTHONPATH=/home/user/es_uc7/python \
 python3 /home/user/es_uc7/scripts/run_miplib_benchmark.py --worker-ours $R/.miplib_cache/$p.mps --time-limit 600 --threads 1
rm -f $o/*.bas; cd $o; ls cutlp_r*.mps | sort -V | head -n -1 | xargs -r rm
