#!/bin/bash
# map14860-20・map18 の根の被約費用のサブ MIP を、当方 (前処理の後、diag.patch の版) と HiGHS (サブ MIP の前処理の前、hd2) で書き出す。1T・直列
# bash dumpsub.sh <当方の版の木> <hd2> <置き場>
cd "$(dirname "$0")"; W=$1; H=$2; O=$3; C=../../.miplib_cache
for p in map14860-20 map18; do mkdir -p $O/$p
  HIGHS_NODELP=1 HIGHS_SUBDIAG=1 HIGHS_SUBDUMP=$O/$p timeout 200 $H $C/$p.mps time_limit=90 2> $O/$p/h.err > $O/$p/h.out
  env PYTHONPATH=$W/python OPENBLAS_NUM_THREADS=1 ENOMOTO_MIP_LOG=1 ENOMOTO_MIP_SUBMIP_VERBOSE=1 ENOMOTO_MIP_DEBUG_RHSTAT=1 ENOMOTO_T_MIP_SEED=1 ENOMOTO_MIP_HEURGAP=d ENOMOTO_MIP_HEUR1T=r ENOMOTO_MIP_DEBUG_DUMP_SUB=$O/$p/o \
    timeout 300 python3 $W/scripts/run_miplib_benchmark.py --worker-ours $C/$p.mps --time-limit 90 --threads 1 > $O/$p/o.log 2>&1
  grep -E "SUBDIAG (begin|end)" $O/$p/h.err | head -12; grep -E "DUMPSUB|root reduced|sub-MIP:" $O/$p/o.log | cut -c1-230 | head -12
done
