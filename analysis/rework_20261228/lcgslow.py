"""infab.py を ENOMOTO_MIP_LCGMEM=1,ENOMOTO_MIP_TKSCAN=1 で流したログから、LCG の進みを両腕で比べる (8.6 節): python3 lcgslow.py <結果.jsonl>"""
import json, math, re, sys
D = {}
for d in map(json.loads, open(sys.argv[1])):
    L = open(f"{sys.argv[1]}.log/{d['p']}_{d['q']}_{d['seed']}_{d['t']}_{d['arm']}.err").read()
    B = [(float(o), float(s), int(c)) for o, s, c in re.findall(r"LCGMEM thread budget \S+ tree \S+ own (\S+) secs (\S+) conflicts (\d+)", L)]
    tk = re.findall(r"^TKSCAN (\{.*\})", L, re.M); k = json.loads(tk[-1]).get("lcg", [0] * 5) if tk else [0] * 5
    st = [int(x) for x in re.findall(r", stack (\d+) ", L)]; w = re.findall(r"^LEROWINF (\{.*\})", L, re.M)
    D[d["p"], d["seed"], d["arm"]] = dict(n=len(B), own=sum(b[0] for b in B), s=sum(b[1] for b in B), c=sum(b[2] for b in B), st=max(st, default=0), b=d["bound"], obj=d["obj"], rss=d["rss_mb"], k=k, w=json.loads(w[-1])["tight"] if w else None)
print("| 問題 | 種 | 区切り | LCG の秒 | 矛盾 | 矛盾 ÷ 秒の比 | 手間あたりの秒の比 | 記録の最長 | 締め | 下界 | 暫定解 | 常駐 MB |\n|---|---|---|---|---|---:|---:|---|---:|---|---|---|")
R = {}
for p, s, a in D:
    if a != "off": continue
    x, y = D[p, s, "off"], D[p, s, "on"]; f = lambda k, g="{}": g.format(x[k]) + " → " + g.format(y[k]); r = t = None
    if x["s"] > 0 and y["s"] > 0:
        if x["c"]: r = (y["c"] / y["s"]) / (x["c"] / x["s"]); R.setdefault(p, []).append(r)
        if x["own"] and y["own"]: t = (y["s"] / y["own"]) / (x["s"] / x["own"])
    print(f"| {p} | {s} | {f('n')} | {f('s', '{:.1f}')} | {f('c')} | {'—' if r is None else f'{r:.3f}'} | {'—' if t is None else f'{t:.2f}'} | {f('st')} | {y['w']} | {f('b', '{:.7g}')} | {f('obj')} | {f('rss')} |")
for p, v in R.items(): print(p, "矛盾 ÷ 秒の比", [round(x, 3) for x in v], "幾何平均 %.3f" % (math.exp(sum(map(math.log, v)) / len(v)) if min(v) > 0 else 0))
