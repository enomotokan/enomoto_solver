import json,sys,collections,math
D=collections.defaultdict(lambda:{'0':[],'1':[]})
for l in open(sys.argv[1]): n,v,r,p=json.loads(l); D[n][v].append((r[0],float(r[1]) if r[1]!='None' else None,float(r[2]),p))
sh=an=0; L=[]
for n,d in D.items():
    if not(d['0'] and d['1']): continue
    a,b=d['0'][0],d['1'][0]
    if a[3]!=b[3]: sh+=1; print('形',n,a[3],b[3])
    if a[0]!=b[0] or (a[1] is not None and b[1] is not None and abs(a[1]-b[1])>1e-6*(1+abs(a[1]))): an+=1; print('答え',n,a[:2],b[:2])
    L.append((n,min(x[2] for x in d['0']),min(x[2] for x in d['1'])))
print(len(L),'問 形の違い',sh,'答えの違い',an,'秒の和',sum(x[1] for x in L),sum(x[2] for x in L),'比 (+0.01 秒)',math.exp(sum(math.log((x[2]+.01)/(x[1]+.01)) for x in L)/max(1,len(L))))
for x in sorted(L,key=lambda x:-abs(x[2]-x[1]))[:6]: print(x)
