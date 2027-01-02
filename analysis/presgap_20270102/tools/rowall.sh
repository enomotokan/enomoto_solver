#!/bin/bash
S=/tmp/claude-0/s/899415427383/scratchpad; R=/home/user/enomoto_solver; f=$1; p=$(basename $f .mps.gz); o=$S/dump3/$p.mps; cd $S; export TMPDIR=$S/tmp LPT=40
[ -s $o.gz ] || { ENOMOTO_MIP_DEBUG_DUMP_PRESOLVED2=$o ENOMOTO_MIP_DEBUG_STOP_PRESOLVED=2 PYTHONPATH=$R/python timeout 200 python3 $R/analysis/rel240g_20261228/worker.py ours $f 150 1 1e-4 >/dev/null 2>&1; [ -s $o ] && gzip -1 $o; }
if [ -s $o.gz ]; then timeout 330 python3 $S/tl/rowlcg.py $S/rowprobe2 $o.gz $p 100 20 30 1 2>/dev/null || echo "{\"p\": \"$p\", \"fail\": \"run\"}"; else echo "{\"p\": \"$p\", \"fail\": \"dump\"}"; fi
