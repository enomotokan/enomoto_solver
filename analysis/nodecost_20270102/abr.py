import json,sys,collections as C,math,statistics as st
D=C.defaultdict(dict)
for d in map(json.loads,open(sys.argv[1])): D[d["p"],d["th"]][d["arm"],d["i"]]=d
for (p,th),v in D.items():
    I=sorted({i for _,i in v if ("pcrbzw",i) in v and ("pcrbz",i) in v})
    f=(lambda d:d["cpu"]/d["nodes"]*1e6)
    r=[f(v["pcrbzw",i])/f(v["pcrbz",i]) for i in I]
    same=len({(d["nodes"],d["obj"],d["lb"]) for d in v.values()})==1
    w=[v["pcrbzw",i]["t"]/v["pcrbz",i]["t"] for i in I]
    print(f"| {p} | {th} | {min(f(v['pcrbz',i]) for i in I):.1f} → {min(f(v['pcrbzw',i]) for i in I):.1f} | {math.exp(sum(map(math.log,r))/len(r)):.3f} | {' '.join(f'{x:.3f}' for x in r)} | {'一致' if same else '-'} |")
