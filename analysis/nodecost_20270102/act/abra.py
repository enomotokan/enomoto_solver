import json,sys,collections as C,math,statistics as st
D=C.defaultdict(dict)
for d in map(json.loads,open(sys.argv[1])): D[d["p"],d["th"]][d["arm"],d["i"]]=d
for (p,th),v in D.items():
    I=sorted({i for _,i in v if ("pcrbzwa",i) in v and ("pcrbzw",i) in v})
    f=(lambda d:d["cpu"]/d["nodes"]*1e6)
    r=[f(v["pcrbzwa",i])/f(v["pcrbzw",i]) for i in I]
    same=len({(d["nodes"],d["obj"],d["lb"]) for d in v.values()})==1
    w=[v["pcrbzwa",i]["t"]/v["pcrbzw",i]["t"] for i in I]
    print(f"| {p} | {th} | {min(f(v['pcrbzw',i]) for i in I):.1f} → {min(f(v['pcrbzwa',i]) for i in I):.1f} | {math.exp(sum(map(math.log,r))/len(r)):.3f} | {' '.join(f'{x:.3f}' for x in r)} | {'一致' if same else '-'} |")
