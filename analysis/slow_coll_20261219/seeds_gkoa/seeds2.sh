#!/bin/bash
# neos-503737 4T を種 4〜8 で先端と 0.2.1 に足す (種 1〜3 では先端 1/3・0.2.1 2/3 が解けた。差が本物かを見る)
S=/tmp/claude-0/s/756211973318/scratchpad/slow; W=/home/user/es_slow; C=$W/.miplib_cache
cd $S
for s in 4 5 6 7 8; do
  echo "503737 tip4 s$s $(SEED=$s python3 tsrun2.py $W $C/neos-503737.mps 4 600 logs/503737.tip4s$s.err)"
  echo "503737 v021_4 s$s $(SEED=$s PY=/home/user/es_coll/.v021env/bin/python python3 tsrun2.py $W $C/neos-503737.mps 4 600 logs/503737.v021_4s$s.err)"
done
