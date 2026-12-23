#!/bin/bash
# PRBEXT2=efg の既定化の確かめ (README 14 節): 先端で、既定 (efg) と PRBEXT2=0 (前の形) を並べる。1T・種 1・ログあり
cd "$(dirname "$0")/../../../.."
O=analysis/det1tfg_20261222/prbext/default
touch .git/measuring
for spec in mzzv42z:300 neos-5273874-yomtsa:120 triptim7:120; do
  p=${spec%%:*}; tl=${spec##*:}
  M=$(ls .miplib_cache/$p.mps* | head -1)
  for a in def p2off; do
    V=; [ $a = p2off ] && V=0
    env OPENBLAS_NUM_THREADS=1 ENOMOTO_T_MIP_SEED=1 ENOMOTO_MIP_THREADS=1 ENOMOTO_MIP_LOG=1 ${V:+ENOMOTO_MIP_PRBEXT2=$V} python3 scripts/run_miplib_benchmark.py --worker-ours $M --time-limit $tl --threads 1 > $O/${p}_$a.out 2> $O/${p}_$a.err
    ext=$(grep -c "PRBEXT: .*runs past" $O/${p}_$a.err)
    psum=$(grep -o "PRELCG P pass [0-9]*: probed [0-9]* of [0-9]* ([0-9.]*s" $O/${p}_$a.err | grep -o "([0-9.]*s" | tr -d '(s' | paste -sd+ | bc)
    lp=$(grep -m1 -c "solving the root LP" $O/${p}_$a.err)
    echo "$p $a $(python3 -c "import json;d=json.load(open('$O/${p}_$a.out'));print(d['status'],round(d['time'],1),d['nodes'],d.get('bound'))") ext $ext Psecs $psum rootLP $lp"
    gzip -f $O/${p}_$a.err
  done
done
rm -f .git/measuring
