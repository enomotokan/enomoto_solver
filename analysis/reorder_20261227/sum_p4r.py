"""④ の集計: P58 の ×1・q1・q2 を、4T 300 秒で既定 (p4r_def) と REORDER=s (p4r_s) を問題ごとに交互に流した結果 (4T は節点が決定的でない)。
python3 sum_p4r.py /home/user/p4r/res_p4r_t4.jsonl > sum_p4r.txt"""
import json,math,random,sys,gzip,re
ok=lambda r: r['result']['status'] in ('optimal','Optimal')
sec=lambda r: r['result']['time'] if ok(r) else r['tl']
R=sys.argv[1] if len(sys.argv)>1 else 'res_p4r_t4.jsonl'
L=[json.loads(l) for l in open(R)]
D={r['problem']:r for r in L if r['tag']=='p4r_def'}; S={r['problem']:r for r in L if r['tag']=='p4r_s'}
ps=sorted({p.split('__')[0] for p in D}); V=['','__q1','__q2']
def ratio(pairs):
    g={}
    for a,c in pairs: g.setdefault(a['problem'].split('__')[0],[]).append(math.log((sec(c)+10)/(sec(a)+10)))
    ks=sorted(g); n=sum(len(v) for v in g.values()); rnd=random.Random(1); bs=[]
    for _ in range(10000):
        s=[x for _ in ks for x in g[ks[rnd.randrange(len(ks))]]]; bs.append(math.exp(sum(s)/len(s)))
    bs.sort(); return f"{math.exp(sum(x for v in g.values() for x in v)/n):.3f} [{bs[249]:.3f}, {bs[9749]:.3f}] 解けた {sum(ok(a) for a,_ in pairs)}→{sum(ok(c) for _,c in pairs)}"
print('問題',len(ps),'欠け',[p+v for p in ps for v in V if p+v not in D or p+v not in S])
print('p4r_s / p4r_def (同じ時間帯、交互)')
for v in V: print(' ',v or '×1',ratio([(D[p+v],S[p+v]) for p in ps]))
print('  3 通り (主)',ratio([(D[p+v],S[p+v]) for p in ps for v in V]))
print('同じ札の中の q1・q2 / ×1')
for t,X in [('p4r_def',D),('p4r_s',S)]: print(' ',t,ratio([(X[p],X[p+v]) for p in ps for v in V[1:]]))
kept={v:0 for v in V}; same=[]
for p in ps:
    for v in V:
        try: t=gzip.open(f'../removeC_20261224/logs/p4r_s_{p+v}_s1.log.gz','rt').read()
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
# s が元のままにした組 (同じ計算を 2 回流したのと同じ) の比は、4T の揺れの大きさの目安になる
K=[];N=[]
for p in ps:
    for v in V:
        t=gzip.open(f'../removeC_20261224/logs/p4r_s_{p+v}_s1.log.gz','rt').read()
        m=re.search(r'MIP: REORDER s:.*?use (original|reordered)',t)
        (K if m and m.group(1)=='original' else N).append((D[p+v],S[p+v]))
print('元のままの組の比 (揺れの目安)',ratio(K)); print('並べ直した組の比',ratio(N))
