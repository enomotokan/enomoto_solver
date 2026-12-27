"""jobs_g の表: 問題・種ごとに腕を並べる。piperout-08 は前処理の秒 (求解器に入るまで)・前処理の後の秒も。python3 tab_g.py res_g.jsonl"""
import gzip, json, re, sys
R = {}
for l in open(sys.argv[1]):
    r = json.loads(l); R[(r["threads"], r["problem"], r["seed"], r["tag"])] = r
ks = sorted({k[:3] for k in R})
for k in ks:
    out = []
    for t in ("def", "am", "a", "def_f0", "am_f0", "def_f1", "am_f1"):
        tag = ("g4_" if k[0] == 4 else "g_") + t; r = R.get(k + (tag,))
        if not r: continue
        x = r["result"]; s = f"{t} {x['time']:.1f}" + ("" if x["status"] == "optimal" else "*") + f" n{x['nodes']}"
        if "piperout" in k[1]:
            z = gzip.open(f"logs/{tag}_{k[1]}_s{k[2]}.log.gz", "rt").read()
            tot = float(re.findall(r"solve returned \w+ after ([\d.]+)s", z)[-1]); m = re.findall(r"before the first presolve LCG round .*\(([\d.]+)s\)\n", z)
            s += f" [前処理 {m[-1] if m else '?'}, 周 {len(re.findall('presolve again after probing .round', z))}, 探査 {len(re.findall('PRELCG P: probing by', z))}]"
        out.append(s)
    print(f"{k[0]}T {k[1]} 種{k[2]}: " + " | ".join(out))
