import json,sys,math,random
D={}
for l in open(sys.argv[1]):
    n,a,st,t,o,nd=json.loads(l); D.setdefault(n,{})[a]=(st,t,o,nd)
D={n:d for n,d in D.items() if len(d)==2}; L=[]
for n,d in D.items():
    a,b=d['切'],d['入']
    if a[0]!=b[0]: print('状態',n,a,b)
    if a[0]==b[0]=='optimal' and abs(a[2]-b[2])>1e-6*(1+abs(a[2])): print('答え',n,a,b)
    if 'optimal' in (a[0],b[0]): L.append((math.log((b[1]+1)/(a[1]+1)),n,a[1],b[1]))
m=lambda v:math.exp(sum(v)/len(v)); v=[x[0] for x in L]; random.seed(0); bs=sorted(m(random.choices(v,k=len(v))) for _ in range(10000))
print(len(D),'問 解けた 切',sum(d['切'][0]=='optimal' for d in D.values()),'入',sum(d['入'][0]=='optimal' for d in D.values()),'比 (+1 秒) %.3f (95%% %.3f〜%.3f)'%(m(v),bs[250],bs[9750]),'n',len(v))
for x in sorted(L,key=lambda x:-abs(x[0]))[:8]: print(' ',x[1],'%.1f -> %.1f'%x[2:])
