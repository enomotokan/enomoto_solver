# p34.jsonl の "0" (元の版) の結果を使い回して、別の版だけ走らせる: p58x.py 版 出力 秒 並列
import sys,json,re
EXTRA=sys.argv[5:]
sys.argv=[sys.argv[0],*sys.argv[1:]]; lib,out,TL,J=sys.argv[1:5]
s=open('/tmp/claude-0/s/690987479085/scratchpad/bf/p58q34.py').read()
s=s[:s.index('def job(n):')]; sys.argv=['x',out,TL,J]; exec(s,globals()); ARM.update(N=(lib,dict(v.split('=') for v in EXTRA)))
old={n:r for n,r in map(json.loads,open('/tmp/claude-0/s/690987479085/scratchpad/bf/p34.jsonl'))}
def job(n):
    r=old[n]; nl=r.get('nl'); q=run(n,'N',nl); b=r['02'] if nl else r['0']; return n,nl,b,q
done={json.loads(l)[0] for l in open(out)} if os.path.exists(out) else set(); d=0
with open(out,'a') as fo, ThreadPoolExecutor(int(J)) as ex:
    for n,nl,b,q in ex.map(job,[n for n in ns if n not in done]):
        fo.write(json.dumps([n,nl,b,q])+'\n'); fo.flush()
for l in open(out):
    n,nl,b,q=json.loads(l)
    if any(b.get(k)!=q.get(k) for k in ('nodes','it','obj','bound')): d+=1; print(n,nl,{k:(b.get(k),q.get(k)) for k in ('status','nodes','it','obj','bound')})
print('違う',d)
