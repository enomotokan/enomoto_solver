import json, glob, math
E={}; H={}
for f in glob.glob('analysis/rel240f_20261223/res_s*.jsonl'):
    for l in open(f):
        r=json.loads(l)
        if r['cfg']=='def_t1' and not r.get('tail'): E[r['problem']]=r['result']
import glob as G
for l in (x for f in G.glob('analysis/rel240d_20261209/res_s*.jsonl') for x in open(f)):
    r=json.loads(l)
    if r['cfg']=='highs_t1' and not r.get('tail'): H[r['problem']]=r['result']
out=[]
for p,e in E.items():
    h=H.get(p)
    if not h or e['status']!='time_limit': continue
    eo,eb,ho,hb=e.get('objective'),e.get('bound'),h.get('objective'),h.get('bound')
    if None in (eo,eb,ho,hb) or any(abs(v)>1e20 for v in (eo,eb,ho,hb)): continue
    sc=max(abs(eo),abs(ho),1.0)
    if eo>ho+1e-6*sc: continue            # 当方の解が HiGHS 以上に良いか同じ
    short=(hb-eb)/sc                       # 下界の負け (目的の大きさで割る)
    if short<=1e-3: continue
    out.append((short,p,eo,eb,ho,hb,h['status']))
out.sort(reverse=True)
print(len(E),len(H),len(out))
for o in out[:30]: print('%.4f %s ours %.6g/%.6g highs %.6g/%.6g %s'%o)
