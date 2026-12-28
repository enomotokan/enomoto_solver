import json,math,random,sys
d={}
for l in open(sys.argv[1]):
    n,a,*r=json.loads(l); d.setdefault(n,{})[a]=r
V=[v for v in {a for x in d.values() for a in x} if v!='libR'][0]
L={n:math.log((min(x[V][1] or 60,60)+10)/(min(x['libR'][1] or 60,60)+10)) for n,x in d.items() if len(x)==2}
v=list(L.values()); g=random.Random(1); b=sorted(sum(g.choices(v,k=len(v)))/len(v) for _ in range(20000))
print(len(v),'比 %.4f [%.3f, %.3f]'%tuple(math.exp(q) for q in(sum(v)/len(v),b[500],b[19500])),'解けた',*[(a,sum(x[a][0]=='optimal' for x in d.values())) for a in('libR',V)])
for n,x in sorted(d.items(),key=lambda t:-abs(L[t[0]])):
    a,c=x['libR'],x[V]; m=a[0]==c[0]=='optimal' and abs(a[2]-c[2])>1e-4*(1+abs(a[2]))
    if abs(L[n])>.15 or a[0]!=c[0] or m: print(' ',n,a,c,'答えの違い' if m else '')
