import json,sys,math
rs=[json.loads(l) for l in open(sys.argv[1])]
def ok(r): return r and r.get('root_bound') is not None and r.get('root_lp') is not None and r['status'] not in ('error','timeout','infeasible')
rows=[]
for r in rs:
    d,z=r['def'],r['zh']
    if not(ok(d) and ok(z)): rows.append((r,None));continue
    objs=[x['objective'] for x in (d,z) if x.get('objective') is not None and math.isfinite(x['objective'])]
    lp=d['root_lp']
    sgn=1
    if objs and min(objs)<lp-1e-6: sgn=-1   # 最大化
    best=(min(objs) if sgn>0 else max(objs)) if objs else None
    db,zb=d['root_bound'],z['root_bound']
    if d['status']=='optimal': db=d['objective']
    if z['status']=='optimal': zb=z['objective']
    gap=(best-lp)*sgn if best is not None else None
    diff=(zb-db)*sgn
    gc=diff/gap if gap and gap>1e-6*max(1,abs(best)) else None
    rows.append((r,dict(diff=diff,gc=gc,dt=z['time']-d['time'],rt=(z['time']+0.1)/(d['time']+0.1),zc=z['zh_chosen'])))
for S in ('p58','coll'):
    sel=[(r,a) for r,a in rows if S in r['sets']]
    good=[(r,a) for r,a in sel if a]
    up=[(r,a) for r,a in good if a['gc'] is not None and a['gc']>0.01]
    dn=[(r,a) for r,a in good if a['gc'] is not None and a['gc']<-0.01]
    rt=[a['rt'] for r,a in good]
    g=math.exp(sum(map(math.log,rt))/len(rt)) if rt else 0
    print(f"== {S}: 対象 {len(sel)} 比較可 {len(good)} 上がる(>1%) {len(up)} 下がる {len(dn)} 根の時間比 幾何平均 {g:.3f}  zh で選ばれた>0 {sum(1 for r,a in good if a['zc']>0)}")
    for r,a in sorted(up,key=lambda x:-x[1]['gc']):
        sh=r['shape'];print(f"  + {r['problem']:28s} gc {a['gc']*100:6.1f}%  時間比 {a['rt']:.2f} ({r['def']['time']:.1f}->{r['zh']['time']:.1f}s) zc {a['zc']} pair {sh.get('pair_rows')} long {sh.get('long_rows')}")
    for r,a in sorted(dn,key=lambda x:x[1]['gc']):
        sh=r['shape'];print(f"  - {r['problem']:28s} gc {a['gc']*100:6.1f}%  時間比 {a['rt']:.2f} ({r['def']['time']:.1f}->{r['zh']['time']:.1f}s) zc {a['zc']} pair {sh.get('pair_rows')} long {sh.get('long_rows')}")
    lr=[(r,a) for r,a in sel if r['shape'].get('long_rows',0)>0]
    print(f"  culgoa 形 (long_rows>0): {len(lr)}")
    for r,a in lr:
        sh=r['shape'];print(f"    {r['problem']:28s} pair {sh.get('pair_rows')} long {sh.get('long_rows')} ngen {sh.get('ngen')} gc {None if not a or a['gc'] is None else round(a['gc']*100,1)}")
bad=[r['problem'] for r,a in rows if not a]
print('比較不可',len(bad),bad)
