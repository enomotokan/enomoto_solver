"""P58 (ro) と組 A (ow3) を合わせた REORDER=s / 既定。問題単位で選び直す (108 問)。python3 sum_comb.py > sum_comb.txt"""
import json,math,random
ok=lambda r: r['result']['status'] in ('optimal','Optimal')
sec=lambda r: r['result']['time'] if ok(r) else r['tl']
def load(f,tag): return {r['problem']:r for r in map(json.loads,open(f)) if r['seed']==1 and r['tag']==tag}
sets=[('P58',load('res_ro_t1.jsonl','ro_def'),load('res_ro_t1.jsonl','ro_s')),('組A',load('res_ow3_t1.jsonl','ow3_def'),load('res_ow3_t1.jsonl','ow3_s'))]
V=['','__q1','__q2']
def ratio(g):
    ks=sorted(g); n=sum(len(v) for v in g.values()); rnd=random.Random(1); bs=[]
    for _ in range(10000):
        s=[x for _ in ks for x in g[ks[rnd.randrange(len(ks))]]]; bs.append(math.exp(sum(s)/len(s)))
    bs.sort(); return f"{math.exp(sum(x for v in g.values() for x in v)/n):.3f} [{bs[249]:.3f}, {bs[9749]:.3f}] ({len(ks)} 問)"
def grp(vs,which):
    g={}
    for name,D,S in sets:
        if name not in which: continue
        ps={p.split('__')[0] for p in D}
        for p in ps:
            for v in vs: g.setdefault(name+':'+p,[]).append(math.log((sec(S[p+v])+10)/(sec(D[p+v])+10)))
    return g
for which in [('P58',),('組A',),('P58','組A')]:
    print('+'.join(which))
    for v in V: print('  ',v or '×1',ratio(grp([v],which)))
    print('   q1・q2',ratio(grp(V[1:],which)))
    print('   3 通り',ratio(grp(V,which)))
