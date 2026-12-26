import json,sys,math,random,collections
R=collections.defaultdict(dict)
for l in open(sys.argv[1]):
    d=json.loads(l)
    if 'time' not in d['result']: continue
    R[(d['problem'],d['seed'])][d['tag']]=d['result']
tags=sorted({t for v in R.values() for t in v}); base=sys.argv[2]
print('tags',tags,'組',len(R))
for t in tags:
    c=collections.Counter(v[t]['status'] for v in R.values() if t in v); print(t,dict(c),'秒計',round(sum(v[t]['time'] or 0 for v in R.values() if t in v),1))
ps=sorted({p for p,_ in R})
for t in tags:
    if t==base: continue
    L=collections.defaultdict(list)
    for (p,s),v in R.items():
        if t in v and base in v: L[p].append(math.log((v[t]['time']+10)/(v[base]['time']+10)))
    m={p:sum(x)/len(x) for p,x in L.items()}; k=list(m); random.seed(1)
    b=sorted(math.exp(sum(m[random.choice(k)] for _ in k)/len(k)) for _ in range(10000))
    print(t,'問',len(k),'比 %.4f [%.4f, %.4f]'%(math.exp(sum(m.values())/len(k)),b[250],b[9749]))
print('変化の大きい順')
for p in ps:
    row=[]
    for s in sorted(s for q,s in R if q==p):
        v=R[(p,s)]; row.append(' / '.join('%s%.2f'%('' if v[t]['status']=='infeasible' else v[t]['status'][:5]+':',v[t]['time'] or -1) if t in v else '-' for t in tags))
    ts=[[float(x.split(':')[-1]) for x in r.split(' / ') if x!='-'] for r in row]
    if any(max(x)-min(x)>1 for x in ts if x): print(p,' | '.join(row))
