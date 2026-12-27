# dano3_5 は d sl sl d sl d、cygnet は d sl で直列に回し、ログ (競いごとの秒) と CPU 秒を残す: bash rep.sh <ログの置き場>
cd "$(dirname "$0")"; L=$1; R=$(cd ../..; pwd); i=0
for t in dano3_5:d dano3_5:sl dano3_5:sl dano3_5:d dano3_5:sl dano3_5:d neos-5052403-cygnet:d neos-5052403-cygnet:sl; do
  p=${t%:*}; a=${t#*:}; i=$((i+1)); x=; [ $a = sl ] && x="ENOMOTO_MIP_G5SEQ_LEAD=1 ENOMOTO_MIP_G5SEQ_SAME=1"
  env $x PYTHONPATH=$R/python OPENBLAS_NUM_THREADS=1 ENOMOTO_DEBUG_RACE=1 python3 ../comp07_20261225/onerun.py $p 1 1 600 > $L/$i.out 2> $L/$i.err
  python3 - $L/$i $a <<'P' | tee -a rep.jsonl
import json,re,sys
j=json.loads(open(sys.argv[1]+'.out').read().strip().splitlines()[-1]); g=open(sys.argv[1]+'.err',errors='replace').read()
s=[float(x) for x in re.findall(r"G5SEQ scale: unscaled.* at ([\d.]+)s",g)]
c=re.findall(r"^MIP: TICKS cpu ([\d.]+)",g,re.M)
j.update(arm=sys.argv[2],races=len(s),race_s=round(sum(s),2),race_each=s[:12],cpu=float(c[-1]) if c else None); print(json.dumps(j))
P
done; echo REP_DONE
