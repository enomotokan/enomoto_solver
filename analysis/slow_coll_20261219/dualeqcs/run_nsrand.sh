#!/bin/bash
# nsrand-ipx: 既定と ENOMOTO_MIP_DUALEQ_CS=1 を 1T・4T 600 秒で (種 1)。結果は nsrand_<腕>_t<スレッド>.json
cd "$(dirname "$0")/../../.."
D=analysis/slow_coll_20261219/dualeqcs
for t in 1 4; do for arm in D CS; do
  o=$D/nsrand_${arm}_t$t.json; [ -s $o ] && continue
  e=X=1; [ $arm = CS ] && e=ENOMOTO_MIP_DUALEQ_CS=1
  env OPENBLAS_NUM_THREADS=1 $e python3 scripts/run_miplib_benchmark.py --worker-ours .miplib_cache/nsrand-ipx.mps --time-limit 600 --threads $t > $o.tmp 2> $D/nsrand_${arm}_t$t.err && mv $o.tmp $o
  echo "$arm t$t: $(cat $o)"
done; done
