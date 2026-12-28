"""⑤ の集計: 門 h の 4T の確認。29 問 × ×1・q5・q6、既定 (g4_def) と h (g4_h)、4T・種 1・300 秒、対ごとに先後を入れ替え。
python3 sum_g4.py res_g4_t4.jsonl > sum_g4.txt"""
import json,math,random,sys,gzip,re
ok=lambda r: r['result']['status'] in ('optimal','Optimal')
sec=lambda r: r['result']['time'] if ok(r) else r['tl']
R=sys.argv[1] if len(sys.argv)>1 else 'res_g4_t4.jsonl'
L=[json.loads(l) for l in open(R)]
D={r['problem']:r for r in L if r['tag']=='g4_def'}; H={r['problem']:r for r in L if r['tag']=='g4_h'}
first={}
for r in L: first.setdefault(r['problem'],r['tag'])
ps=sorted({p.split('__')[0] for p in D}); V=['','__q5','__q6']
def ratio(pairs):
    if not pairs: return '-'
    g={}
    for a,c in pairs: g.setdefault(a['problem'].split('__')[0],[]).append(math.log((sec(c)+10)/(sec(a)+10)))
    ks=sorted(g); n=sum(len(v) for v in g.values()); rnd=random.Random(1); bs=[]
    for _ in range(10000):
        s=[x for _ in ks for x in g[ks[rnd.randrange(len(ks))]]]; bs.append(math.exp(sum(s)/len(s)))
    bs.sort(); return f"{math.exp(sum(x for v in g.values() for x in v)/n):.3f} [{bs[249]:.3f}, {bs[9749]:.3f}] 対 {n} 解けた {sum(ok(a) for a,_ in pairs)}→{sum(ok(c) for _,c in pairs)}"
gate={}; gsec={}
for p in ps:
    for v in V:
        t=gzip.open(f'../removeC_20261224/logs/g4_h_{p+v}_s1.log.gz','rt').read()
        m=re.search(r'MIP: REORDER h gate:.*?(open|closed) \(([0-9.]+)s\)',t); gate[p+v]=m.group(1) if m else None; gsec[p+v]=float(m.group(2)) if m else None
print('問題',len(ps),'欠け',[p+v for p in ps for v in V if p+v not in D or p+v not in H],'門の行が無い',[k for k,g in gate.items() if g is None])
P=lambda f: [(D[p+v],H[p+v]) for p in ps for v in V if f(p,v)]
print('h / 既定 (同じ時間帯、対ごとに先後を入れ替え)')
print('  3 通り (主)',ratio(P(lambda p,v:True)))
for v in V: print(' ',v or '×1',ratio(P(lambda p,w:w==v)))
print('  q5・q6',ratio(P(lambda p,v:v!='')))
print('  門が開いた (並べ直した) 対',ratio(P(lambda p,v:gate[p+v]=='open')))
print('  門が閉じた (既定と同じ計算) 対',ratio(P(lambda p,v:gate[p+v]=='closed')))
print('  既定が先の対',ratio(P(lambda p,v:first[p+v]=='g4_def')),' h が先の対',ratio(P(lambda p,v:first[p+v]=='g4_h')))
print('  閉じた対のうち既定が先',ratio(P(lambda p,v:gate[p+v]=='closed' and first[p+v]=='g4_def')),' h が先',ratio(P(lambda p,v:gate[p+v]=='closed' and first[p+v]=='g4_h')))
for v in V: print('門が開いた数',v or '×1',sum(gate[p+v]=='open' for p in ps),'/',len(ps))
over=[k for k in gate if gsec[k] is not None and gsec[k]>0.01*sec(H[k])]
print('門の秒: 最大',max(gsec.values()),'解く秒の 1% を超える',len(over),over)
bad=[p+v for p in ps for v in V if ok(D[p+v]) and ok(H[p+v]) and abs(D[p+v]['result']['objective']-H[p+v]['result']['objective'])>1e-6*max(1,abs(D[p+v]['result']['objective']))]
print('目的の不一致',bad)
print('大きく悪くなった (比 1.5 以上、または既定で解けて h で時間切れ)')
for p in ps:
    for v in V:
        a,c=D[p+v],H[p+v]; q=(sec(c)+10)/(sec(a)+10)
        if q>=1.5 or (ok(a) and not ok(c)): print(f'  {p+v} 門 {gate[p+v]} 既定 {sec(a):.1f} h {sec(c):.1f} 比 {q:.2f} 先 {first[p+v]}')
print('大きく良くなった (比 1/1.5 以下、または既定で時間切れで h で解けた)')
for p in ps:
    for v in V:
        a,c=D[p+v],H[p+v]; q=(sec(c)+10)/(sec(a)+10)
        if q<=1/1.5 or (ok(c) and not ok(a)): print(f'  {p+v} 門 {gate[p+v]} 既定 {sec(a):.1f} h {sec(c):.1f} 比 {q:.2f}')
f=lambda r: f"{r['result']['time']:.1f}" if ok(r) else 'TL'
print('問題 既定 ×1/q5/q6 | h ×1/q5/q6 | 門')
for p in ps: print(p,'/'.join(f(D[p+v]) for v in V),'|','/'.join(f(H[p+v]) for v in V),'|','/'.join((gate[p+v] or '?')[0] for v in V))
