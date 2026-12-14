# 型 Q の 6 問: 作る段を切る HiGHS (hsep.patch + typeq/hsep_stage.patch) を根だけで、段を 1 つずつ切って回す。使い方: bash run_stage.sh <venv の python>
V=$1; H=analysis/worse_dual2_20261212/brazil3/hsep.py
for p in germanrr uccase9 neos-2746589-doon neos-5195221-niemur bab2 netdiversion; do
  (HSEP_ROOT=1 $V $H $p s_def 300 >/dev/null 2>&1
   for f in NOIMPLINT NOLIFT NODELTA NOFLIP NOVBD; do env HSEP_ROOT=1 HIGHS_CG_$f=1 $V $H $p s_$(echo $f | tr A-Z a-z) 300 >/dev/null 2>&1; done; echo $p done) &
  while [ $(jobs -r | wc -l) -ge 4 ]; do sleep 5; done
done; wait; echo all-done
