import json,sys,collections
S='/tmp/claude-0/s/690987479085/scratchpad/'; Q='/home/user/enomoto_solver/scripts/lp_fuzz_wide.py'; g={'__name__':'x','__file__':Q}; exec(compile(open(Q).read(),Q,'exec'),g)
D=collections.defaultdict(list)
for l in open(S+'bf/old.jsonl'): r=json.loads(l); D[r['seed'],r['v'],r['t']].append((r['status'],r['obj']))
for s in sorted({k[0] for k in D}):
    p=g['gen'](s,True); H=[v for v in(g['highs'](p,False),g['highs'](p,True)) if v is not None]
    f=lambda x:' '.join(f"{a}:{round(b,4) if b is not None else None}x{c}" for (a,b),c in collections.Counter((a,None if b is None else float('%.7g'%b)) for a,b in x).items())
    print(s,'HiGHS',[float('%.8g'%h) for h in H],*(f"| {v[3]}{t} {f(D[s,v,t])}" for t in(1,4) for v in('libR','libY','libM')),flush=True)
