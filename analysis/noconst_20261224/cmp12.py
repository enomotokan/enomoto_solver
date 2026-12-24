"""12 値をまとめてなくした走と既定の道筋の照合: python3 cmp12.py <難しい 20 問のログの所> → 表。
解けた組は状態・ノード数・目的値・根の下界、時間切れの組は秒を除いた「sub-MIP の結果の行」「ノード数の行」を、両方にある所まで比べる。"""
import glob, gzip, json, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent
SUB = re.compile(r"sub-MIP: (\d+) free columns of (\d+), status (\w+), nodes (\d+), objective (.*?), bound (\S+), [\d.]+s, (\d+) LP iter.*? prop (\d+)")
NOD = re.compile(r"nodes\s+(\d+) open\s+(\d+) lb (\S+) ub (\S+) lp_iters (\d+) sb_iters (\d+).*?heur_iters (\d+)")
def cut(t):
    d = {}; k = 0
    for l in t.splitlines():
        if "tree start" in l: k += 1
        elif m := NOD.search(l): d.setdefault((k, m[1]), m.groups()[1:])
    return [m.groups() for m in SUB.finditer(t)], d
def cmp(p, x, y, t, u):
    q = ("status", "nodes", "objective", "root_bound")
    if x["status"] == y["status"] == "optimal":
        return [k for k in q if x.get(k) != y.get(k)], "解けた"
    (a, b), (c, d) = cut(t), cut(u); w = []; n = min(len(a), len(c)); m = b.keys() & d.keys()
    if (i := next((i for i in range(n) if a[i] != c[i]), None)) is not None: w.append(f"sub{i} {a[i]}→{c[i]}")
    if z := [k for k in b if k in m and b[k] != d[k]]: w.append(f"node{z[0]} {b[z[0]]}→{d[z[0]]}")
    if x.get("root_bound") != y.get("root_bound") and m: w.append(f"root_bound {x.get('root_bound')}→{y.get('root_bound')}")
    return w, f"時間切れ (sub {n}、node 行 {len(m)} を比べた、{x['status']}/{y['status']})"
B = {}
for s in (3, 4):
    for l in open(D / f"res_p58_s{s}.jsonl"):
        r = json.loads(l)
        if r["tag"].endswith("def"): B[r["problem"], s] = r
g = lambda tag, p, s: (lambda f: gzip.open(f, "rt").read() if f.exists() else "")(D / f"logs/{tag}_{p}_s{s}_ours.log.gz")
# 種 4 の既定のログは別の台なので、時間切れの組は res_d4_*.jsonl で走らせ直した既定と比べる
for f in glob.glob(str(D / "res_d4_*.jsonl")):
    for l in open(f):
        r = json.loads(l)
        if r["tag"] == "d4_def" and r["seed"] == 4: B[r["problem"], 4] = r
T = []
for f in sorted(glob.glob(str(D / "res_n12_*.jsonl"))):
    for l in open(f):
        r = json.loads(l); p, s = r["problem"], r["seed"]; b = B[p, s]
        T.append((f"{p} s{s}", *cmp(p, b["result"], r["result"], g(b["tag"], p, s), g("n12_n12", p, s)), b["result"].get("time"), r["result"].get("time")))
L = Path(sys.argv[1])
for a in sorted(L.glob("*_1_a.log")):
    p = a.name[:-8]; t, u = a.read_text(), (L / f"{p}_1_b.log").read_text()
    x, y = json.loads(t.splitlines()[0]), json.loads(u.splitlines()[0]); T.append((f"{p} 難", *cmp(p, x, y, t, u), x.get("time"), y.get("time")))
for n, w, k, a, b in T:
    if w or k != "解けた": print("違う" if w else "同じ", n, k, f"{a:.1f}/{b:.1f}", *w)
print(f"{len(T)} 組中 違う {sum(bool(w) for _, w, *_ in T)}、解けた {sum(k == '解けた' for _, _, k, *_ in T)}")
