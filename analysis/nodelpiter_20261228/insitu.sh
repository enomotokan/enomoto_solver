#!/bin/bash
# map の根の被約費用のサブ MIP を、実際の解き方の中で (renswhy の E7 と同じ札、1T・300 秒)、gz なし (いまの形) とあり (BG_SUB=1) で。bash insitu.sh <当方の版の木>
cd "$(dirname "$0")"; W=$1; ME=$(git rev-parse --git-dir)/measuring; printf "pid %s\nwhat nodelpiter insitu\n" $$ > $ME; mkdir -p logs_i
BIG="ENOMOTO_T_MIP_ROOTCAP_EACH_MIN=300 ENOMOTO_T_MIP_ROOTCAP_TOT=1000 ENOMOTO_T_MIP_ROOTCAP_TOT_TL=1 ENOMOTO_T_MIP_ROOTCAP_REM=1 ENOMOTO_T_MIP_SUBMIP_TIME_MAX=300"
for p in map14860-20 map18; do for b in 0 1; do o=logs_i/${p}_bg$b.log
  [ -s $o.gz ] || { env PYTHONPATH=$W/python OPENBLAS_NUM_THREADS=1 ENOMOTO_MIP_LOG=1 ENOMOTO_MIP_SUBMIP_VERBOSE=1 ENOMOTO_MIP_DEBUG_RHSTAT=1 ENOMOTO_T_MIP_SEED=1 $BIG ENOMOTO_MIP_HEURGAP=d ENOMOTO_MIP_HEUR1T=r ENOMOTO_MIP_NODELP_DIAG=1 ENOMOTO_MIP_NODELP_BG_SUB=$b \
     timeout 360 python3 $W/scripts/run_miplib_benchmark.py --worker-ours ../../.miplib_cache/$p.mps --time-limit 300 --threads 1 > $o 2>&1; gzip $o; }
  echo "== $p bg$b"; zcat $o.gz | grep -m1 "sub-MIP:" | cut -c1-200; zcat $o.gz | grep -m1 "MIP: node diag:" | cut -c1-160; zcat $o.gz | grep -E "^NLSUB sub|^\{" | cut -c1-220
done; done; rm -f $ME; echo INSITU_DONE
