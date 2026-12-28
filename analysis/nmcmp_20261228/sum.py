import json,math,sys
from collections import defaultdict
th=sys.argv[1]; R=defaultdict(dict); tier={}
ref={}
for l in open('/tmp/claude-0/s/690755092843/scratchpad/nm/solu'):
    c=l.split()
    if len(c)>=3 and c[0] in('=opt=','=best='): ref[c[1]]=float(c[2])
for l in open(f'/tmp/claude-0/s/690755092843/scratchpad/nm/res_t{th}.jsonl'):
    r=json.loads(l); x=r['r']; st=str(x.get('status','')).lower(); ok=st in('optimal','infeasible')
    t=x.get('solve_time_s') if r['a']=='nm' else x.get('time'); R[r['p']][r['a']]=(ok,t if t is not None else r['wall'],x.get('obj'),x.get('dual_bound',x.get('bound')),x.get('nodes'),r['rc'],st); tier[r['p']]=r['tier']
C={p:v for p,v in R.items() if len(v)==3}
def g(ts,s): return math.exp(sum(math.log(t+s) for t in ts)/len(ts))-s
for name,T in (('全部',None),('開発40',('tier1','tier2','tier3')),('開発外39',('held',))):
    P=[p for p in C if T is None or tier[p] in T]
    if not P: continue
    print(name,len(P),{a:(sum(C[p][a][0] for p in P),'sgm1 %.2f sgm10 %.2f'%tuple(g([min(C[p][a][1],60) if C[p][a][0] else 60 for p in P],s) for s in(1,10))) for a in('ours','nm','highs')})
for p,v in C.items():
    f=lambda a:('%7.2f'%v[a][1] if v[a][0] else '    TL ')+(' n%-8s'%v[a][4])+('' if v[a][0] else ' o=%s b=%s'%(v[a][2] if v[a][2] is None else '%.5g'%v[a][2],v[a][3] if v[a][3] is None else '%.5g'%v[a][3]))
    bad=[a for a in v if v[a][0] and v[a][2] is not None and p in ref and abs(v[a][2]-ref[p])>2e-4*max(1,abs(ref[p]))]
    print('%-26s %-6s | %-42s| %-42s| %-42s %s'%(p,tier[p],f('ours'),f('nm'),f('highs'),('値違い '+str(bad)+str(ref[p])) if bad else ''), [v[a][5] for a in v if v[a][5]] or '')
