#!/bin/bash
# 直した後 (new) と直す前 (old: ENOMOTO_MIP_FEAS_EARLY_SPLIT=0 ENOMOTO_MIP_BG_DETERM_WAITCUT=0) の 4T、と 1T を、
# 代表 5 問・種を指定して 600 秒でログつきで回す (1 本ずつ順に): bash analysis/speedup_20261204/runfix.sh 'cfg:種 ...' 問題...
# cfg は t1・t4new・t4old。ログは analysis/speedup_20261204/logs2/問題_cfg_s種.{log,out}
cd "$(dirname "$0")/../.."
mkdir -p analysis/speedup_20261204/logs2
specs="$1"; shift
for spec in $specs; do cfg=${spec%%:*}; seed=${spec##*:}
for p in "$@"; do
  case $cfg in t1) th=1; ex="";; t4new) th=4; ex="";; t4old) th=4; ex="ENOMOTO_MIP_FEAS_EARLY_SPLIT=0 ENOMOTO_MIP_BG_DETERM_WAITCUT=0";; esac
  o=analysis/speedup_20261204/logs2/${p}_${cfg}_s$seed
  env $(env | grep -o '^ENOMOTO_[A-Z0-9_]*' | sed 's/^/-u /') $ex ENOMOTO_MIP_THREADS=$th ENOMOTO_T_MIP_SEED=$seed ENOMOTO_MIP_LOG=1 \
    python scripts/run_miplib_benchmark.py --worker-ours .miplib_cache/$p.mps --time-limit 600 --threads $th > $o.out 2> $o.log
done; done
