"""根の LP の値と根の終わりの下界を当方・HiGHS で並べる: python rootval.py。z = どちらかが示した最適値。"""
import glob, gzip, json, re
from pathlib import Path
D = Path(__file__).resolve().parent
Z, V = {}, {}
for f in (D / n for n in ("res.jsonl", "res_h0.jsonl", "res_s.jsonl")):
    for l in open(f):
        r = json.loads(l); x = r["result"]
        if x["status"].lower() == "optimal": Z[r["problem"]] = x["objective"]
        suf = "" if r["threads"] == 1 else f"_t{r['threads']}"
        T = gzip.open(D / "logs" / f"{r['tag']}_{r['problem']}_s{r['seed']}{suf}_{r['solver']}.log.gz", "rt", errors="replace").read()
        if r["solver"] == "ours": v = (x.get("root_lp_value"), x.get("root_bound"))
        else:
            ev = [(m[2], int(m[1]), l.split()[-2]) for l in T.splitlines() if (m := re.match(r"^ *(?:[A-Za-z] )? *(\d+) +\d+ +\d+ +[\d.]+% +(\S+) .* [\d.]+s$", l))]
            lp = next((b for b, n, i in ev if i != "0"), None); root = [b for b, n, i in ev if n == 0]
            v = (lp, root[-1] if root else None)
        V.setdefault((r["problem"], r["threads"]), {}).setdefault(r["solver"], []).append((r["seed"],) + v)
g = lambda x: "—" if x is None else f"{float(x):.8g}"
print("| 問題 | 本 | 最適値 | 当方 根の LP (種) | 当方 根の終わり | HiGHS 根の LP (種) | HiGHS 根の終わり |\n|" + "---|" * 7)
for (p, t), d in sorted(V.items()):
    c = lambda s, k: "・".join(f"{g(v[k])}" + (f" ({v[0]})" if k == 1 else "") for v in sorted(d.get(s, []))) or "—"
    print(f"| {p} | {t}T | {g(Z.get(p))} | {c('ours', 1)} | {c('ours', 2)} | {c('highs', 1)} | {c('highs', 2)} |")
