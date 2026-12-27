"""並べ直し (rr) の集計: 同じ入力の既定・既定の ×1・HiGHS と比べる。近さで選ぶ形も手元の結果で模す。python3 sum_rr.py > sum_rr.txt (analysis/reorder_20261227 で、frac_20261226 の res が要る)"""
import json,math,random
def load(f,tag=None):
    return {r['problem']:r for r in map(json.loads,open(f)) if r['seed']==1 and (tag is None or r['tag']==tag)}
ok=lambda r: r['result']['status'] in ('optimal','Optimal')
sec=lambda r: r['result']['time'] if ok(r) else r['tl']
B=load('../frac_20261226/res_os_t1.jsonl','os_def'); B.update(load('../frac_20261226/res_oq_t1.jsonl'))
H=load('../frac_20261226/res_hg_t1.jsonl'); RR=load('res_rr_t1.jsonl')
ps=sorted({p.split('__')[0] for p in H})
def ratio(pairs):
    g={}
    for a,c in pairs: g.setdefault(a['problem'].split('__')[0],[]).append(math.log((sec(c)+10)/(sec(a)+10)))
    ks=sorted(g); n=sum(len(v) for v in g.values()); rnd=random.Random(1); bs=[]
    for _ in range(10000):
        s=[x for _ in ks for x in g[ks[rnd.randrange(len(ks))]]]; bs.append(math.exp(sum(s)/len(s)))
    bs.sort(); return f"{math.exp(sum(x for v in g.values() for x in v)/n):.3f} [{bs[249]:.3f}, {bs[9749]:.3f}] 解けた {sum(ok(a) for a,_ in pairs)}→{sum(ok(c) for _,c in pairs)}"
M={'':'__r','__q1':'__q1r','__q2':'__q2r'}
print('並べ直し / 同じ入力の既定')
for v,w in M.items(): print(' ',v or '×1','->',w, ratio([(B[p+v],RR[p+w]) for p in ps]))
print('  3 通り', ratio([(B[p+v],RR[p+w]) for p in ps for v,w in M.items()]))
print('並べ直し / 既定 ×1 (元の並びの当たりとの差)')
for w in M.values(): print(' ',w, ratio([(B[p],RR[p+w]) for p in ps]))
print('並べ直しどうし q1r/r, q2r/r', ratio([(RR[p+'__r'],RR[p+'__q1r']) for p in ps]), ratio([(RR[p+'__r'],RR[p+'__q2r']) for p in ps]))
same=sum(1 for p in ps for w in ['__q1r','__q2r'] if ok(RR[p+'__r']) and ok(RR[p+w]) and RR[p+'__r']['result']['nodes']==RR[p+w]['result']['nodes'])
both=sum(1 for p in ps for w in ['__q1r','__q2r'] if ok(RR[p+'__r']) and ok(RR[p+w]))
print('並べ直しどうし 両方解けて節点が同じ',same,'/',both)
print('当方並べ直し / HiGHS (同じ入力)', ratio([(H[p+v],RR[p+w]) for p in ps for v,w in M.items()]))
bad=[(p,w) for p in ps for v,w in M.items() if ok(B[p]) and ok(RR[p+w]) and abs(B[p]['result']['objective']-RR[p+w]['result']['objective'])>1e-6*max(1,abs(B[p]['result']['objective']))]
print('目的の不一致',bad)
f=lambda r: f"{r['result']['time']:.1f}" if ok(r) else 'TL'
print('問題 既定 ×1/q1/q2 | 並べ直し r/q1r/q2r')
for p in ps:
    a=[f(B[p+v]) for v in M]; b=[f(RR[p+w]) for w in M.values()]
    print(p,'/'.join(a),'|','/'.join(b))
# 近さで選ぶ形 (元の行の幅 <= 並べ直しの行の幅なら元のまま) を、手元の結果で模す
S={}
for l in open('agree.txt'):
    t=[x.strip() for x in l.split('|')]
    if len(t)>=5 and t[0] in ps:
        w=[float(x) for x in t[4].split('/')]; S[t[0]]=w  # ×1 / q1 / r
print('近さで選ぶ形 (q2 の幅は数えていないので q1 の幅で代用)')
sel={}
for v,w in M.items():
    pairs=[]; kept=0
    for p in ps:
        own=S[p][0] if v=='' else S[p][1]
        if own<=S[p][2]: pairs.append((B[p+v],B[p+v])); kept+=1
        else: pairs.append((B[p+v],RR[p+w]))
    sel[v]=pairs; print(' ',v or '×1','元のまま',kept,ratio(pairs))
print('  3 通り',ratio(sel['']+sel['__q1']+sel['__q2']))
