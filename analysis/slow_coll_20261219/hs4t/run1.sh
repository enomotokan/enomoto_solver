#!/bin/bash
# 2 問それぞれ、先端 4T と HiGHS 4T を 600 秒、ログを残して続けて回す (同時に 1 つだけ)
cd "$(dirname "$0")"
W=/home/user/es_slow2; C=$W/.miplib_cache
for p in neos-1601936 neos-826650; do
  python3 tsrun2.py $W $C/$p.mps 4 600 logs/${p}_tip_t4.log > logs/${p}_tip_t4.json
  python3 -c "import time,subprocess,sys;t=time.time();subprocess.run([sys.executable,'hrun2.py','$C/$p.mps','4','logs/${p}_highs_t4.log']);print('wall',round(time.time()-t,1))" > logs/${p}_highs_t4.wall
done
