import json,math,sys
R={}
for r in map(json.loads,open(sys.argv[1])): R[r['problem'],r['seed'],r['arm']]=r['r']
for p in ['neos-1456979','swath3','ci-s4']:
    q=[]
    for s in '45678':
        c=[R.get((p,s,a)) for a in '0d']
        f=lambda d:'-' if d is None else f"{d['status'][:7]} {d['time']:.0f}s 解{d['objective']} 界{d['bound']:.6g}"
        print(p,s,'切',f(c[0]),'| 入',f(c[1]))
        if all(c): q.append(math.log((min(c[1]['time'],300)+10)/(min(c[0]['time'],300)+10)))
    if q: print('  比 入/切',round(math.exp(sum(q)/len(q)),3),'組',len(q))
