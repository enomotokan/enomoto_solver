import json,runpy,io,contextlib
with contextlib.redirect_stdout(io.StringIO()): sol=runpy.run_path('/tmp/claude-0/s/899415427383/scratchpad/gain.py')['sol']
R=[json.loads(l) for l in open('/tmp/claude-0/s/899415427383/scratchpad/odd.jsonl') if l.startswith('{')]; ok=[r for r in R if r.get('CO')]
print('全',len(R),'LP が解けた',len(ok),'破れあり C',sum(r['C']['n'][0]>0 for r in ok),'O',sum(r['CO']['n'][1]>0 for r in ok))
for r in ok:
    o=sol.get(r['p']); z=r['lp0']
    if o is None or abs(o-z)<1e-9: continue
    a,b=[100*(r[k]['lp']-z)/(o-z) for k in('C','CO')]
    if b>=1: print(f"{r['p']:28s} C {a:5.1f}% CO {b:5.1f}% 本数 {r['CO']['n']} 終わり {r['C']['done'],r['CO']['done']} 秒 {r['CO']['t']}")
