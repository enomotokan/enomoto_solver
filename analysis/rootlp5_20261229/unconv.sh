# 内点法のやり直しを「収束しなかったとき」に変える試作 (ENOMOTO_T_XO_IPM_RETRY_UNCONV=1) の比べ: 未収束だった問題と、普通に収束する 30 問 (cnt.jsonl で
# 1〜60 秒のうち、内点法の反復の多い 15 問と残りから等間隔に 15 問)。1T・直列・200 秒、腕の順は問題ごとに入れ替え。bash unconv.sh <作業の置き場> <版の python/>
cd "$(dirname "$0")"; W=$1; export FULL=1 SWEEP_PY=$2; M=../../.git/measuring; [ -e $M ] && { echo ほかの計測中; exit 1; }; printf "pid $$\nwhat rootlp5 unconv\n" > $M; trap "rm -f $M" EXIT
P=$(python3 - <<'P'
import json,re,os
con=[]
for r in map(json.loads,open("../rootheavy_20261228/cnt.jsonl")):
    m=re.findall(r"CROSSOVER ipm status=(\w+) iters=(\d+)","\n".join(r["L"]))
    if m and m[-1][0]=="Optimal" and 1<r["t"]<60 and os.path.exists(f"../../.miplib_cache/{r['p']}.mps"): con.append((-int(m[-1][1]),r["p"]))
con.sort(); a=con[:15]; b=con[15:]; b=[b[i*len(b)//15] for i in range(15)]
print(" ".join(p for _,p in a+b))
P
)
i=0; for p in trento1 momentum1 snp-02-004-104 neos-4722843-widden neos-2987310-joes eilA101-2 $P supportcase19; do
  i=$((i+1)); o="b u"; [ $((i%2)) = 0 ] && o="u b"
  for a in $o; do if [ $a = u ]; then SUF=u ENOMOTO_T_XO_IPM_RETRY_UNCONV=1 python3 ../rootheavy_20261228/sweep.py unconv.jsonl 200 1 $W miplib $p; else SUF=b python3 ../rootheavy_20261228/sweep.py unconv.jsonl 200 1 $W miplib $p; fi; done
done
