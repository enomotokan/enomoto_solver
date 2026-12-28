import json,math,sys
S=sys.argv[1]
d={}
for l in open(S+'/w28/res.jsonl'):
    x=json.loads(l); d[(x['n'],x['q'],str(x['k']))]=x
ks=sorted({k for _,_,k in d}); print('腕',ks,'本',len(d))
allr=[]
for q in sorted({q for _,q,_ in d}):
    p=[(n,d[(n,q,ks[0])],d[(n,q,ks[1])]) for n in sorted({n for n,qq,_ in d if qq==q}) if (n,q,ks[0]) in d and (n,q,ks[1]) in d]
    lr=[math.log((b['r']['time']+10)/(a['r']['time']+10)) for _,a,b in p]
    allr+=lr
    ok=lambda x:x['r']['status'].lower() in('optimal','infeasible')
    print(repr(q),len(p),'組 比',round(math.exp(sum(lr)/len(lr)),4),'解けた',sum(ok(a) for _,a,_ in p),sum(ok(b) for _,_,b in p),'印あり',sum(a['neg']>0 for _,a,_ in p),sum(b['neg']>0 for _,_,b in p),'MB',round(math.exp(sum(math.log(b['mb']/a['mb']) for _,a,b in p)/len(p)),3))
    for (n,a,b),r in sorted(zip(p,lr),key=lambda t:-abs(t[1]))[:14]:
        print('  ',n,round(math.exp(r),3),a['r']['time'],b['r']['time'],a['r']['status'],b['r']['status'],a['r'].get('objective'),b['r'].get('objective'),'印',a['neg'],b['neg'],'MB',a['mb'],b['mb'])
    for n,a,b in p:
        if ok(a) and ok(b):
            x,y=a['r'].get('objective'),b['r'].get('objective')
            if x is not None and y is not None and abs(x-y)>1e-4*max(1,abs(x)): print('  目的の違い',n,x,y)
if allr:
    m=sum(allr)/len(allr); s=(sum((v-m)**2 for v in allr)/(len(allr)-1)/len(allr))**.5
    print('全部',len(allr),round(math.exp(m),4),'±',round(s,4))
