#!/bin/bash
# 種 1〜3 で先端 (es_slow) を回す。neos-503737 は 4T、neos-941313 は 1T。600 秒。0.2.1 は 503737 4T を 3 回 (種は読まないが 4T の揺れを見る)
S=/tmp/claude-0/s/756211973318/scratchpad/slow; W=/home/user/es_slow; C=$W/.miplib_cache
cd $S
for s in 1 2 3; do
  echo "503737 tip4 s$s $(SEED=$s python3 tsrun2.py $W $C/neos-503737.mps 4 600 logs/503737.tip4s$s.err)"
done
for s in 1 2 3; do
  echo "503737 v021_4 s$s $(SEED=$s PY=/home/user/es_coll/.v021env/bin/python python3 tsrun2.py $W $C/neos-503737.mps 4 600 logs/503737.v021_4s$s.err)"
done
for s in 1 2 3; do
  echo "941313 tip1 s$s $(SEED=$s python3 tsrun2.py $W $C/neos-941313.mps 1 600 logs/941313.tip1s$s.err)"
done
