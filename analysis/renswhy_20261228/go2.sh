#!/bin/bash
# 2 節: 切り分け。当方は版 45834bedd4 (/home/user/es_hg2)、1T・種 1、サブ MIP の診断つき。既存の札だけを使う
#  E1 候補: ENOMOTO_MIP_HEUR1T=r (根のカットの各回の LP から被約費用の候補をためる) を map14860-20・map18・taipa に
#  E2 手間: ENOMOTO_T_MIP_SUBMIP_TIME_MAX=60 (根のサブ MIP の固定の上限 6 秒を 60 秒に) を neos-941313 に、E1+E2 を map14860-20・map18 に
#  E3 LP: HiGHS の前処理後の問題 (presolved) と、それに最初の根のカットを足した問題 (rootcuts) を当方で解く (neos-595904・neos-633273)
cd "$(dirname "$0")"
W=/home/user/es_hg2; HD=/home/user/hdiag/src/highspy-1.16.1/b/hdiag; C=/home/user/enomoto_solver/.miplib_cache; SUB=/home/user/rw_sub
echo $$ > /home/user/enomoto_solver/.git/measuring
ours() { # 問題ファイル 秒 名前 [環境変数...]
  m=$1; t=$2; o=$3; shift 3
  [ -s logs2/$o.log.gz ] || env PYTHONPATH=$W/python OPENBLAS_NUM_THREADS=1 ENOMOTO_MIP_LOG=1 ENOMOTO_MIP_SUBMIP_VERBOSE=1 ENOMOTO_MIP_DEBUG_RHSTAT=1 ENOMOTO_T_MIP_SEED=1 "$@" \
     timeout $((t+60)) python3 $W/scripts/run_miplib_benchmark.py --worker-ours $m --time-limit $t --threads 1 2>&1 | gzip > logs2/$o.log.gz
  echo "$o done $(date -u +%H:%M)"
}
mkdir -p logs2
for p in neos-595904 neos-633273; do
  [ -s $SUB/$p/rootcuts.mps ] || { mkdir -p $SUB/$p; HIGHS_SUBDIAG=1 HIGHS_ROOTDUMP=1 HIGHS_SUBDUMP=$SUB/$p OPENBLAS_NUM_THREADS=1 timeout 60 $HD $C/$p.mps 20 0 2>&1 | grep -E "rootdump|HDIAG"; }
  ours $SUB/$p/presolved.mps 60 ${p}_E3pre
  ours $SUB/$p/rootcuts.mps 60 ${p}_E3cut
done
for p in map14860-20 map18 neos-4359986-taipa; do ours $C/$p.mps 150 ${p}_E1 ENOMOTO_MIP_HEUR1T=r; done
ours $C/neos-941313.mps 200 neos-941313_E2 ENOMOTO_T_MIP_SUBMIP_TIME_MAX=60
for p in map14860-20 map18; do ours $C/$p.mps 150 ${p}_E12 ENOMOTO_MIP_HEUR1T=r ENOMOTO_T_MIP_SUBMIP_TIME_MAX=60; done
rm -f /home/user/enomoto_solver/.git/measuring
echo GO2_DONE
