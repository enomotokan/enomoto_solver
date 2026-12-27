"""nw04 の並べ替えごとの表。python3 tab_e.py res_e.jsonl"""
import gzip, json, math, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent
R = {(r["problem"], r["tag"]): r for r in map(json.loads, open(sys.argv[1]))}
tags = sorted({t for _, t in R}); ps = sorted({p for p, _ in R})
def info(t, p, s):
    L = gzip.open(D / "logs" / f"{t}_{p}_s{s}.log.gz", "rt").read()
    i = L.find("early root reduced costs stored"); inc = re.findall(r"new incumbent ([-\d.e+]+) at node", L[:i]); fx = re.search(r"stored \((\d+)", L[i - 10:])
    j = L.find("MIP:   root reduced cost:"); m = re.search(r"sub-MIP: (\d+) free.*?status (\w+), nodes (\d+), objective (\S+), bound \S+ ([\d.]+)s", L[j:]) if j > 0 else None
    return f"{float(inc[-1]) if inc else math.nan:.0f} / {fx and fx[1]} / {(m[1] + ' ' + m[2] + ' ' + m[3] + ' ノード ' + m[4].rstrip(',') + ' ' + m[5] + '秒') if m else '-'}"
print("| 並び | " + " | ".join(tags) + " | 既定の (固定の時点の暫定解 / 固定した列 / サブ MIP) | " + tags[1] + " の同じもの |\n|" + "---|" * (len(tags) + 3))
S = {t: [] for t in tags}
for p in ps:
    if any((p, t) not in R for t in tags): continue
    v = {t: R[p, t]["result"].get("time") for t in tags}
    for t in tags: S[t].append(math.log((v[t] + 10) / (v[tags[0]] + 10)))
    print(f"| {p} | " + " | ".join(f"{v[t]:.1f} ({R[p,t]['result']['status']}, {R[p,t]['result'].get('objective')})" for t in tags) + " | " + " | ".join(info(t, p, R[p, t]["seed"]) for t in tags[:2]) + " |")
for t in tags: print(t, "(秒+10) の比", round(math.exp(sum(S[t]) / len(S[t])), 3), "n", len(S[t]))
