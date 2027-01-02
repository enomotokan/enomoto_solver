import json,collections,gzip,re,statistics as S
W='/home/user/enomoto_solver/'; A=collections.defaultdict(list); ty=collections.Counter()
for l in open('scan.jsonl'):
    r=json.loads(l); x=r['res'] or {}; c=r['cl'][-1]
    if c is None: continue
    e=x.get('time') or r['end'] or 0
    if e-c<=max(5,.15*e): continue
    f=W+r['f']; t=gzip.open(f,'rt',errors='replace').read() if f.endswith('gz') else open(f,errors='replace').read()
    m=re.findall(r'(?m)^MIP: (?:CLOSESTOP: the tree was closed|LCGTHREAD: closed at|the LCG thread).*?\((?:incumbent .*, )?(\d+\.\d+)s\)',t)
    k='受け取った (遅れて)' if m else '受け取りの行なし'
    ty[k]+=1; b=r['f'].split('/')[-1]; b=re.sub(r'(_t4|_s\d|_ours|\.log|\.gz)','',b); A[k].append((round(e-c,1),round(c,1),round(float(m[0]),1) if m else None,round(e,1),x.get('status'),b,r['f']))
print(ty)
for k,v in A.items():
    print('##',k)
    for z in sorted(v,key=lambda z:-z[0])[:60 if 'なし' in k else 12]: print(*z[:6])
json.dump(A,open('late2.json','w'))
