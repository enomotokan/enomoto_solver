import json,sys,collections
T=collections.defaultdict(dict)
for l in open(sys.argv[1]): r=json.loads(l); T[(r["p"],r["seed"])][r["arm"]]=r
A=[]; [A.append(a) for t in T.values() for a in t if a not in A]
print("| 問題 | 種 | "+" | ".join(A)+" |\n|"+"---|"*(len(A)+2))
f=lambda r: "-" if r is None else f"{r['root']:.8g} ({r['rounds']} 周・{r['sec']:.1f} 秒)" if r["root"] is not None else r["out"][:60] or "なし"
for (p,s),t in sorted(T.items()): print(f"| {p} | {s} | "+" | ".join(f(t.get(a)) for a in A)+" |")
