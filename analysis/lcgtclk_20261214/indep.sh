#!/bin/bash
# LCGTCLK の切・0・a で、LCG の数え方 (既定・LINMIR_TICK=0・LCGTKX=0) を変えたときの専用スレッドの切れを比べる (4T、種 1、60 秒)。
# 使い方 (リポジトリの根から): bash analysis/lcgtclk_20261214/indep.sh [問題 ...] → analysis/lcgtclk_20261214/indep/<問題>_<時計>_<数え方>_<回>.lcgtk2.gz と res.txt
set -u
D=analysis/lcgtclk_20261214/indep; mkdir -p $D
probs=${*:-qiu timtab1}
for p in $probs; do for r in 1 2; do for m in off a; do for c in def lm0 tkx0; do
  e="ENOMOTO_MIP_LCGTK_DIAG=2"
  [ $m != off ] && e="$e ENOMOTO_MIP_LCGTCLK=$m"
  [ $c = lm0 ] && e="$e ENOMOTO_MIP_LINMIR_TICK=0"
  [ $c = tkx0 ] && e="$e ENOMOTO_MIP_LCGTKX=0"
  f=$D/${p}_${m}_${c}_$r
  env $e ENOMOTO_MIP_THREADS=4 ENOMOTO_T_MIP_SEED=1 OPENBLAS_NUM_THREADS=1 python scripts/run_miplib_benchmark.py --worker-ours .miplib_cache/$p.mps --time-limit 60 --threads 4 > $f.out 2> $f.err
  grep LCGTK2 $f.err | gzip > $f.lcgtk2.gz
  python3 - "$f" "$p" "$m" "$c" "$r" >> $D/res.txt <<'P'
import sys,re,json,statistics as st
f,p,m,c,r=sys.argv[1:]
o=[json.loads(l) for l in open(f+'.out') if l.strip().startswith('{')][-1]
pat=re.compile(r"LCGTK2: thr lcg wall ([0-9.e-]+) ticks ([0-9.e+-]+)")
S=[(float(a),float(b)) for a,b in pat.findall(open(f+'.err').read())]
th=[json.loads(l.split(':',1)[1]) for l in open(f+'.err') if l.startswith('LCGTHREAD: {')]
ls=th[-1]['lcg_secs'] if th else 0
print(json.dumps({"p":p,"clk":m,"cnt":c,"rep":int(r),"status":o["status"],"time":round(o["time"],2),"nodes":o.get("nodes"),"slices":len(S),
  "wall_med":round(st.median(x[0] for x in S),4) if S else None,"wall_sum":round(sum(x[0] for x in S),3),"ticks_sum":round(sum(x[1] for x in S)/1e9,3),
  "lcg_secs":ls,"lcg_share":round(ls/max(o["time"],1e-9),3)},ensure_ascii=False))
P
  rm -f $f.err
done; done; done; done
