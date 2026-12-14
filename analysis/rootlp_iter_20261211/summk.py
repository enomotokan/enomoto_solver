"""res_cmpk.jsonl の集計: python summk.py res_cmpk.jsonl <1|4>"""
import json,sys,math
rs=[json.loads(l) for l in open(sys.argv[1])]
th=sys.argv[2]
d={}
for r in rs:
    if r['threads']!=th: continue
    d.setdefault(r['problem'],{})[r['cfg']]=r
solved=lambda r: r['result']['status'] in ('optimal','infeasible')
for c in ('def','keep'): print(c, 'solved', sum(solved(v[c]) for v in d.values() if c in v))
lg=[];diff=[]
for p,v in d.items():
    if 'def' not in v or 'keep' not in v: continue
    a,b=v['def'],v['keep']
    ta=min(max(a['result']['time'] or 60,1),60); tb=min(max(b['result']['time'] or 60,1),60)
    lg.append(math.log(tb/ta))
    capd=(a['cap'],a['ipmfail'],b['cap'],b['ipmfail'])
    same= a['result']['status']==b['result']['status'] and a['result']['objective']==b['result']['objective'] and a['result']['nodes']==b['result']['nodes']
    if any(capd) or not same and (abs(tb-ta)>0.2*ta+1 or solved(a)!=solved(b)):
        print(f"{p:28s} def {a['result']['status']:10s} {ta:6.1f} nodes {a['result']['nodes']} cap/fail {a['cap']}/{a['ipmfail']} | keep {b['result']['status']:10s} {tb:6.1f} nodes {b['result']['nodes']} cap/fail {b['cap']}/{b['ipmfail']} | obj {a['result']['objective']} {b['result']['objective']}")
print('geomean keep/def', math.exp(sum(lg)/len(lg)), 'n', len(lg))
print('problems with cap hit (def):', sum(1 for v in d.values() if v.get('def',{}).get('cap',0)>0), 'ipm failed:', sum(1 for v in d.values() if v.get('def',{}).get('ipmfail',0)>0))
print('identical (status,obj,nodes):', sum(1 for v in d.values() if 'def' in v and 'keep' in v and all(v['def']['result'][k]==v['keep']['result'][k] for k in ('status','objective','nodes'))))
