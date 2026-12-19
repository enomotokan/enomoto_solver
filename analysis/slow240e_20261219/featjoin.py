"""featscan.sh の出力 (feat.txt) と PRBSIMPLE 比べの結果 (res_s*.jsonl・res_M.jsonl) を問題ごとに並べる。
使い方: python3 analysis/slow240e_20261219/featjoin.py feat.txt
列: 1 回目の PRELCG P の含意の締めの数 (def → fn)、根の界 (15 秒、def / fn)、時間の比 fn/def (解けた組の秒の相乗平均、ずらし 1、全スレッド数・種)。"""
import collections, glob, json, math, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent
F = {}
for l in open(sys.argv[1]):
    m = re.match(r"(\S+) (def|fn) \| (\S+) (\S+) (\S+) \| (.*)", l.strip())
    if not m: continue
    p, a, st, t, rb, pl = m.groups()
    calls = [c for c in pl.split(";") if c]
    imp = [int(x) for x in re.findall(r"(\d+) implied bounds", pl)]
    secs = [float(x) for x in re.findall(r"implied bounds \(([\d.]+)s", pl)]
    F[(p, a)] = dict(imp1=imp[0] if imp else None, imps=sum(imp), secs=sum(secs), rb=None if rb == "None" else float(rb), ncall=len(calls))
R = collections.defaultdict(dict)
for f in glob.glob(str(D / "res_s*.jsonl")) + [str(D / "res_M.jsonl")]:
    for l in open(f):
        d = json.loads(l); a, t = d["cfg"].split("_")
        R[(d["problem"], t, d["seed"])][a] = d["result"]
ratio = collections.defaultdict(list)
for (p, t, s), v in R.items():
    if "def" in v and "fn" in v and v["def"].get("time") and v["fn"].get("time"):
        ratio[p].append(math.log((min(v["fn"]["time"], 600) + 1) / (min(v["def"]["time"], 600) + 1)))
rows = []
for p in sorted({k[0] for k in F}):
    d, n = F.get((p, "def"), {}), F.get((p, "fn"), {})
    r = math.exp(sum(ratio[p]) / len(ratio[p])) if ratio[p] else None
    rows.append((p, d.get("imp1"), n.get("imp1"), d.get("imps"), n.get("imps"), d.get("rb"), n.get("rb"), d.get("secs"), n.get("secs"), r, len(ratio[p])))
print("| 問題 | 含意 1 回目 def → fn | 含意 全回 def → fn | 根の界 15 秒 def / fn | PRELCG P 秒 def / fn | 時間比 fn/def (組数) |")
print("|---|---|---|---|---|---|")
fmt = lambda x: "—" if x is None else (f"{x:.6g}" if isinstance(x, float) else str(x))
for p, a1, b1, a, b, ra, rb_, sa, sb, r, k in sorted(rows, key=lambda x: -((x[4] or 0) - (x[3] or 0))):
    print(f"| {p} | {fmt(a1)} → {fmt(b1)} | {fmt(a)} → {fmt(b)} | {fmt(ra)} / {fmt(rb_)} | {fmt(sa)} / {fmt(sb)} | {'—' if r is None else f'{r:.2f}'} ({k}) |")
