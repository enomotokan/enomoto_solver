"""③ の集計: P58 の外の組 A の 50 問で、REORDER=s (ow3_s) と既定 (ow3_def) を同じ時間帯に交互に流した結果。
python3 sum_ow3.py /home/user/ow3/res_ow3_t1.jsonl > sum_ow3.txt"""
import json,math,random,sys,gzip,re
ok=lambda r: r['result']['status'] in ('optimal','Optimal')
sec=lambda r: r['result']['time'] if ok(r) else r['tl']
R=sys.argv[1] if len(sys.argv)>1 else 'res_ow3_t1.jsonl'
L=[json.loads(l) for l in open(R)]
D={r['problem']:r for r in L if r['tag']=='ow3_def'}; S={r['problem']:r for r in L if r['tag']=='ow3_s'}
ps=sorted({p.split('__')[0] for p in D}); V=['','__q1','__q2']
def ratio(pairs):
    g={}
    for a,c in pairs: g.setdefault(a['problem'].split('__')[0],[]).append(math.log((sec(c)+10)/(sec(a)+10)))
    ks=sorted(g); n=sum(len(v) for v in g.values()); rnd=random.Random(1); bs=[]
    for _ in range(10000):
        s=[x for _ in ks for x in g[ks[rnd.randrange(len(ks))]]]; bs.append(math.exp(sum(s)/len(s)))
    bs.sort(); return f"{math.exp(sum(x for v in g.values() for x in v)/n):.3f} [{bs[249]:.3f}, {bs[9749]:.3f}] 解けた {sum(ok(a) for a,_ in pairs)}→{sum(ok(c) for _,c in pairs)}"
print('問題',len(ps),'欠け',[p+v for p in ps for v in V if p+v not in D or p+v not in S])
print('ow3_s / ow3_def (同じ時間帯、交互)')
for v in V: print(' ',v or '×1',ratio([(D[p+v],S[p+v]) for p in ps]))
print('  3 通り (主)',ratio([(D[p+v],S[p+v]) for p in ps for v in V]))
print('同じ札の中の q1・q2 / ×1')
for t,X in [('ow3_def',D),('ow3_s',S)]: print(' ',t,ratio([(X[p],X[p+v]) for p in ps for v in V[1:]]))
kept={v:0 for v in V}; same=[]
for p in ps:
    for v in V:
        try: t=gzip.open(f'../removeC_20261224/logs/ow3_s_{p+v}_s1.log.gz','rt').read()
        except FileNotFoundError: continue
        m=re.search(r'MIP: REORDER s:.*?use (original|reordered)',t)
        if m and m.group(1)=='original':
            kept[v]+=1
            if ok(D[p+v]) and ok(S[p+v]) and D[p+v]['result']['nodes']!=S[p+v]['result']['nodes']: same.append(p+v)
print('s が元のままにした数',kept,'そのうち節点が既定と違う',same)
bad=[p+v for p in ps for v in V if ok(D[p+v]) and ok(S[p+v]) and abs(D[p+v]['result']['objective']-S[p+v]['result']['objective'])>1e-6*max(1,abs(D[p+v]['result']['objective']))]
print('目的の不一致',bad)
f=lambda r: f"{r['result']['time']:.1f}" if ok(r) else 'TL'
print('問題 既定 ×1/q1/q2 | s ×1/q1/q2')
for p in ps: print(p,'/'.join(f(D[p+v]) for v in V),'|','/'.join(f(S[p+v]) for v in V))
