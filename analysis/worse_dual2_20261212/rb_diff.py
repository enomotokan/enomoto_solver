# CUTFLAT の比べ: 問題ごとの根の下界と木に入る時刻の def との違い
import json,sys
f,th=sys.argv[1],sys.argv[2]; seed=sys.argv[3] if len(sys.argv)>3 else None
R={}
for l in open(f):
    r=json.loads(l)
    if r['threads']!=th or (seed and r['seed']!=seed): continue
    R[(r['problem'],r['seed'],r['cfg'])]=r['result']
def rel(a,b):
    if a is None or b is None: return None
    return (a-b)/max(1.0,abs(b))
for arm in (sys.argv[4].split(',') if len(sys.argv)>4 else ['a','ab','abc']):
    up=[];dn=[]
    for (p,s,c),r in R.items():
        if c!=arm: continue
        d=R.get((p,s,'def'))
        if not d: continue
        x=rel(r.get('root_bound'),d.get('root_bound'))
        if x is None: continue
        if x>1e-6: up.append((p,s,x))
        if x<-1e-6: dn.append((p,s,x,d.get('tree_start'),r.get('tree_start')))
    print(f"== {arm}: 根の下界 上がった {len(up)} / 下がった {len(dn)}")
    for p,s,x,t0,t1 in sorted(dn,key=lambda z:z[2]):
        print(f"  下: {p}/{s} {x:+.2e} 木入り {t0} -> {t1}")
