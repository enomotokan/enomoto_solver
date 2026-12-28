"""m と f に分ける比べのまとめ (12 節)。害の判定は q2・元の種 2・3 の 28 組、(秒 + 10) の比、問題の塊の bootstrap。python3 fm.py res_fm.jsonl"""
import json,math,random,sys
D={};T=300;R='ENOMOTO_MIP_REORDER=0'
for l in open(sys.argv[1]):
    d=json.loads(l);a=d['arm'].replace(R+'+','').replace('ENOMOTO_MIP_TICKFILL=','')
    a='def' if a==R else a;D[d['p'],d['seed'],a]=d
A=['csdm','csdf','csdfm'];ok=lambda d:d['status']=='optimal'
t=lambda d:min(d['time'],T) if ok(d) else T
K=sorted({k[:2] for k in D})
for k in K:
    print(*k,*[f"{a}:{t(D[k+(a,)]):.1f}/{D[k+(a,)]['nodes']}{'' if ok(D[k+(a,)]) else '*'}" for a in ['def']+A])
print('異常',[(k,d['err'],d['status']) for k,d in D.items() if d['err'] or d['status'] not in('optimal','time_limit')])
for p in {k[0].replace('__q2','') for k in K}:
    o=[d['obj'] for k,d in D.items() if k[0].replace('__q2','')==p and ok(d)]
    if o and max(o)-min(o)>1e-4*max(1,abs(o[0])): print('食い違い',p,min(o),max(o))
def show(n,KK):
    for a in A:
        B={}
        for k in KK: B.setdefault(k[0].replace('__q2',''),[]).append(math.log((t(D[k+(a,)])+10)/(t(D[k+('def',)])+10)))
        f=lambda L:math.exp(sum(map(sum,L))/sum(map(len,L)));L=list(B.values());r=random.Random(1)
        b=sorted(f(r.choices(L,k=len(L))) for _ in range(10000))
        same=sum(D[k+(a,)]['nodes']==D[k+('def',)]['nodes'] for k in KK)
        print(n,a,len(KK),f"{f(L):.3f} [{b[250]:.3f}, {b[9750]:.3f}]",'解けた',sum(ok(D[k+('def',)]) for k in KK),'→',sum(ok(D[k+(a,)]) for k in KK),'ノード同じ',same,'問題ごと',{p:round(f([v]),2) for p,v in B.items()})
show('判定',[k for k in K if k[1]!='1'])
show('q2 判定',[k for k in K if k[1]!='1' and 'q2' in k[0]]);show('元 判定',[k for k in K if k[1]!='1' and 'q2' not in k[0]])
show('q2種1',[k for k in K if k[1]=='1'])
