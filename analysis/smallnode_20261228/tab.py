import json,sys,collections
R=collections.defaultdict(dict)
for d in map(json.loads,open(sys.argv[1])): R[d["p"],d["seed"],d["tl"]][d["arm"]]=d
for k,v in R.items():
    print("##",*k)
    for a,d in v.items(): print(f"  {a:8} {d['status'][:9]:9} {d['time']:7.1f} n={d['nodes']:8} obj={d['obj']} bd={d['bound']:.4f}")
