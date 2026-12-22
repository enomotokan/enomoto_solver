#!/bin/bash
# 1T だけの既定の下書き (../es_cl = 8989c815e + draft_1t.patch) の確かめ。基準は ../es_tip (8989c815e)。再開できる。
cd /home/user/es_cl
export OPENBLAS_NUM_THREADS=1 PYTHONPATH=/home/user/es_cl/python
for k in $(env | grep -o '^ENOMOTO_[A-Z0-9_]*'); do unset $k; done
O=/tmp/claude-0/s/228584872117/scratchpad/cl3
cdr() { o=$1; shift; if [ -f $o ] && grep -q "全部一致\|一致しない\|→" $o && [ "$(grep -c '→' $o)" -ge 6 ]; then return 0; fi
  echo "== check_default $o $*"; python3 analysis/protoscreen_20261124/check_default.py "$@" > $o 2>$o.err; tail -7 $o; }
cdr $O/check_none.out
cdr $O/check_0.out ENOMOTO_MIP_CLAUSELEN=0
cdr $O/check_t4.out ENOMOTO_MIP_THREADS=4
python3 /tmp/claude-0/s/228584872117/scratchpad/cmp_cl.py $O/cmp.jsonl | tail -1 || exit 1
for t in 1 4; do o=$O/fuzz_short_t$t.out
  if [ -f $o ] && [ "$(awk '/^== fuzz_symrestart_a/{f=1} f&&/^rc=/{print 1}' $o)" = 1 ]; then continue; fi
  touch $o; OUT=$o bash /tmp/claude-0/s/228584872117/scratchpad/fuzz_short.sh $t "" >> $o 2>&1
done
echo ALLDONE
