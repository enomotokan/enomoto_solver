import json,math,random,collections,sys
S=sys.argv[1]
P58=[x for x in open(S+'/p58.txt').read().strip().split(',') if x not in ('drayage-25-23','hypothyroid-k1','sp150x300d')]  # 段 1 の対照 3 問は PLSB の判定が従来と同じ (道筋は変わらない) ので、58 問の比では 1 とみなす
OLD="beasleyC3 n2seq36q neos-2978193-inde neos-3381206-awhea neos859080 pg5_34 tbfp-network".split()
R=[json.loads(l) for l in open(S+'/sb_pl.jsonl')]+[json.loads(l) for l in open(S+'/sb_s1.jsonl') if json.loads(l)['arm'] in ('def','pl0')]
def t(r): return min(r['result'].get('time') or 300, 300)
for th in (1,4):
  g=collections.defaultdict(dict)
  for r in R:
    if r['threads']==th: g[(r['problem'],r['seed'])][r['arm']]=r
  probs=sorted({p for p,s in g})
  print(f'== {th}T')
  for grp,name in ((P58,'P58'),(OLD,'0.1.7 の切り分けの問題')):
    L=[];solved={'def':0,'pl0':0};n=0;mm=[]
    for p in probs:
      if p not in grp: continue
      ks=[k for k in g if k[0]==p and 'def' in g[k] and 'pl0' in g[k]]
      if not ks: continue
      lr=sum(math.log(t(g[k]['pl0'])+1)-math.log(t(g[k]['def'])+1) for k in ks)/len(ks)
      L.append((p,lr))
      for k in ks:
        n+=1
        for a in ('def','pl0'): solved[a]+=g[k][a]['result']['status'] in ('optimal','infeasible')
        a,b=g[k]['def']['result'],g[k]['pl0']['result']
        if a['status']==b['status']=='optimal' and abs(a['objective']-b['objective'])>1e-6*max(1,abs(a['objective'])): mm.append(k)
    N=len(L); s=sum(x for _,x in L)
    if not N: continue
    def ci(div):
      random.seed(1); bs=[]
      for _ in range(4000):
        smp=[random.choice(L)[1] for _ in L]; bs.append(math.exp(sum(smp)/div))
      bs.sort(); return round(bs[100],3),round(bs[3899],3)
    print(f' {name}: 動いた {N} 問 比 {math.exp(s/N):.3f} 区間 {ci(N)}', end='')
    if name=='P58': print(f' / 58 問に直した比 {math.exp(s/58):.3f} 区間 {ci(58)}', end='')
    print(f' / 解けた (回) def {solved["def"]} pl0 {solved["pl0"]} / {n}、食い違い {mm}')
    big=sorted(L,key=lambda x:x[1]); print('   速い', [(p,round(math.exp(x),2)) for p,x in big[:5]], '遅い', [(p,round(math.exp(x),2)) for p,x in big[-5:]])
