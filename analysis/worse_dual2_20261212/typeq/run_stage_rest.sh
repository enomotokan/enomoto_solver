# run_stage.sh の続き: hsep.jsonl にまだない (問題, 段) だけを回す。使い方: bash run_stage_rest.sh <venv の python>
V=$1; H=analysis/worse_dual2_20261212/brazil3/hsep.py; J=analysis/worse_dual2_20261212/brazil3/hsep.jsonl
has() { grep -q "\"problem\": \"$1\".*\"tag\": \"$2\"\|\"tag\": \"$2\".*\"problem\": \"$1\"" $J; }
for p in uccase9 neos-2746589-doon neos-5195221-niemur bab2 netdiversion; do
  (for f in DEF NOIMPLINT NOLIFT NODELTA NOFLIP NOVBD; do t=s_$(echo $f | tr A-Z a-z); has $p $t && continue
     if [ $f = DEF ]; then e=X=1; else e=HIGHS_CG_$f=1; fi
     env HSEP_ROOT=1 $e $V $H $p $t 300 >/dev/null 2>&1; done; echo $p done) &
  while [ $(jobs -r | wc -l) -ge 4 ]; do sleep 5; done
done; wait; echo all-done
