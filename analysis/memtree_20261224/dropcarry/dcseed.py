"""種の揺れと腕の差を分ける: python3 dcseed.py ファイル 前 後 [同じ道筋の組を探す別ファイル..]"""
import sys,json,math,random,collections
f,a,b=sys.argv[1:4]; R={}
for x in open(f):
    x=json.loads(x); R[x['p'],x['seed'],x['arm']]=x
T=lambda x:math.log(x['time']+1)
d=collections.defaultdict(list); same=[]
for (p,s,k),x in R.items():
    if k==a and (p,s,b) in R:
        y=R[p,s,b]; v=T(y)-T(x); d[p].append(v)
for p,v in d.items(): print(p,' '.join(f'{math.exp(x):.2f}' for x in v))
# 同じノード数・同じ問題・同じ種の別の腕や別の走との秒の差 = 台の揺れ
g=collections.defaultdict(list)
for h in [f]+sys.argv[4:]:
    for x in open(h):
        x=json.loads(x); g[x['p'],x['seed'],x['nodes']].append(T(x))
for v in g.values(): same+=[abs(v[i]-v[j]) for i in range(len(v)) for j in range(i)]
if same: same.sort(); print('同じ道筋らしい組',len(same),'秒の差の中央値',round(math.exp(same[len(same)//2]),3),'最大',round(math.exp(same[-1]),3))
# 分散の分解: 問題ごとの平均の差と、問題の中の種の揺れ
P=list(d); m=sum(sum(v)/len(v) for v in d.values())/len(P)
n=sum(len(v)-1 for v in d.values()); s2=sum((x-sum(v)/len(v))**2 for v in d.values() for x in v)/max(n,1)
se=math.sqrt(sum(s2/len(v) for v in d.values()))/len(P)
print(f'平均の比 {math.exp(m):.3f}、種の揺れ 1 走あたり ×{math.exp(math.sqrt(s2)):.2f}、種だけの誤差での 95% [{math.exp(m-1.96*se):.3f}, {math.exp(m+1.96*se):.3f}]')
random.seed(1); B=[]
for _ in range(20000):
    q=[d[random.choice(P)] for _ in P]; B.append(sum(sum(random.choice(v) for _ in v)/len(v) for v in q)/len(q))
B.sort(); print(f'問題と種の二段の取り直し 95% [{math.exp(B[500]):.3f}, {math.exp(B[19500]):.3f}]')
w=[x for v in d.values() for x in v]; print('速い組',sum(x<0 for x in w),'/',len(w))
