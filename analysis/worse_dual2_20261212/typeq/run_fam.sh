# 型 Q の 6 問: HiGHS (hsep の版) を根だけで、族を 1 つずつ切って回す (HEAD5 の依頼 2026-12-13)。使い方: bash run_fam.sh <venv の python>
V=$1; H=analysis/worse_dual2_20261212/brazil3/hsep.py
for p in germanrr uccase9 neos-2746589-doon neos-5195221-niemur bab2 netdiversion; do
  (HSEP_ROOT=1 $V $H $p q_def 300 >/dev/null 2>&1
   for f in tab path impl clique modk; do HSEP_ROOT=1 HIGHS_SEP_OFF=$f $V $H $p q_no$f 300 >/dev/null 2>&1; done; echo $p done) &
  while [ $(jobs -r | wc -l) -ge 4 ]; do sleep 5; done
done; wait; echo all-done
