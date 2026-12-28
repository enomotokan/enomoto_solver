#!/bin/bash
# 8 節: サブ MIP の前処理の後の大きさの差を、HiGHS の前処理の規則を 1 つずつ切って数える (1 ノードの重さ (y) は SWEEP-LP が受け持つ)
cd "$(dirname "$0")"
W=/home/user/es_rw; HD=/home/user/hdiag/src/highspy-1.16.1/b/hdiag; SUB=/home/user/rw_sub
echo $$ > /home/user/enomoto_solver/.git/measuring; mkdir -p logs4
# 前処理の後の大きさの差: HiGHS の規則を 1 つずつ切る (hpre)。当方の前処理の後は上の当方のログの「presolve: rows」の行
HS=/home/user/hdiag/src/highspy-1.16.1
[ -x $HS/b/hpre ] || (cd $HS && g++ -O2 -std=c++17 hpre.cpp -Ihighs -Ib -Ib/highs -Iextern -o b/hpre b/lib/libhighs.a -Lb/lib -lhighs_extras -Wl,-rpath,$HS/b/lib -lpthread -lz)
for f in $SUB/map18/h1.mps $SUB/map14860-20/h1.mps /home/user/enomoto_solver/.miplib_cache/neos-595904.mps; do n=$(basename $(dirname $f))_$(basename $f .mps)
  [ -s logs4/hpre_$n.txt ] || OPENBLAS_NUM_THREADS=1 timeout 600 $HS/b/hpre $f > logs4/hpre_$n.txt 2>&1; done
# 当方の前処理の後の大きさ (同じ h1.mps を外側の形で 5 秒)
for p in map18 map14860-20; do [ -s logs4/${p}_h1_ours_pre.log.gz ] || env PYTHONPATH=$W/python OPENBLAS_NUM_THREADS=1 ENOMOTO_MIP_LOG=1 ENOMOTO_T_MIP_SEED=1 timeout 120 python3 $W/scripts/run_miplib_benchmark.py --worker-ours $SUB/$p/h1.mps --time-limit 5 --threads 1 2>&1 | grep -E "^MIP: presolve: rows" | gzip > logs4/${p}_h1_ours_pre.log.gz; done
rm -f /home/user/enomoto_solver/.git/measuring; echo GO6_DONE
