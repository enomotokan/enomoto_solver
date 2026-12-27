"""rpm の集計: P58 の ×1・q1 を既定 (そのまま)・r (rcm)・rp (ページランクの点) の入力で、es_ro の既定で同じ時間帯に交互に流した結果。
python3 sum_rpm.py /home/user/rpm/res_rpm_t1.jsonl > sum_rpm.txt"""
import json,math,random,sys
ok=lambda r: r['result']['status'] in ('optimal','Optimal')
sec=lambda r: r['result']['time'] if ok(r) else r['tl']
X={r['problem']:r for r in map(json.loads,open(sys.argv[1] if len(sys.argv)>1 else 'res_rpm_t1.jsonl')) if r['seed']==1}
ps=sorted({p.split('__')[0] for p in X})
def ratio(pairs):
    g={}
    for a,c in pairs: g.setdefault(a['problem'].split('__')[0],[]).append(math.log((sec(c)+10)/(sec(a)+10)))
    ks=sorted(g); n=sum(len(v) for v in g.values()); rnd=random.Random(1); bs=[]
    for _ in range(10000):
        s=[x for _ in ks for x in g[ks[rnd.randrange(len(ks))]]]; bs.append(math.exp(sum(s)/len(s)))
    bs.sort(); return f"{math.exp(sum(x for v in g.values() for x in v)/n):.3f} [{bs[249]:.3f}, {bs[9749]:.3f}] 解けた {sum(ok(a) for a,_ in pairs)}→{sum(ok(c) for _,c in pairs)}"
miss=[p+s for p in ps for s in ['','__r','__rp','__q1','__q1r','__q1rp'] if p+s not in X]
print('欠け',miss)
for w in ['r','rp']:
    print(w,'/ そのまま (同じ時間帯)')
    print('  ×1',ratio([(X[p],X[p+'__'+w]) for p in ps]))
    print('  q1',ratio([(X[p+'__q1'],X[p+'__q1'+w]) for p in ps]))
    print('  2 通り',ratio([(X[p+v],X[p+(v+w if v else '__'+w)]) for p in ps for v in ['','__q1']]))
print('rp / r 2 通り',ratio([(X[p+(v+'r' if v else '__r')],X[p+(v+'rp' if v else '__rp')]) for p in ps for v in ['','__q1']]))
for w,a,b in [('そのまま','',  '__q1'),('r','__r','__q1r'),('rp','__rp','__q1rp')]:
    sn=sum(1 for p in ps if ok(X[p+a]) and ok(X[p+b]) and X[p+a]['result']['nodes']==X[p+b]['result']['nodes'])
    print(f'{w}: q1 側/×1 側',ratio([(X[p+a],X[p+b]) for p in ps]),'節点が同じ',sn,'/',len(ps))
bad=[p+s for p in ps for s in ['__r','__rp'] if ok(X[p]) and ok(X[p+s]) and abs(X[p]['result']['objective']-X[p+s]['result']['objective'])>1e-6*max(1,abs(X[p]['result']['objective']))]
print('目的の不一致',bad)
f=lambda r: f"{r['result']['time']:.1f}" if ok(r) else 'TL'
print('問題 ×1/r/rp | q1/q1r/q1rp')
for p in ps: print(p,'/'.join(f(X[p+s]) for s in ['','__r','__rp']),'|','/'.join(f(X[p+s]) for s in ['__q1','__q1r','__q1rp']))
