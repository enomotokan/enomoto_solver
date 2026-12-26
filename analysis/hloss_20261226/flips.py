"""再スタートの判定を、手間の見積もり C を小さくして読み直す。nice -n 19 python3 flips.py → flips.json
判定は w·s/(w·s+C) ≥ 0.5。広さのログ (breadth.json の本) の根の判定の行のうち、段ごとに最後の「end」の行 (なければ heur resume check、cut round は途中なので数えない) を使う。
C の案: 0.42 C (acfix の実測との比)・0.42 は初回の見積もりにだけ・C の 0 倍 (= 手間ただ、上限)。道筋の先は読めないので、変わる問題の数だけを数える。"""
import gzip, json, re, statistics as S
from collections import defaultdict
from pathlib import Path
A = Path(__file__).resolve().parents[1]; B = json.load(open("breadth.json")); idx = defaultdict(list)
for d in {r["dir"] for r in B}:
    for r in [x for x in B if x["dir"] == d]: idx[d].append(r)
R = re.compile(r"MIP: ROOTRESTART2 (end|heur resume check): next stage ([\d.e+]+)s x shrink ([\d.]+) vs restart cost ([\d.]+)s \((\w+)\).*-> restart (\w+)")
roots = {"gapsplit": A / "gapsplit_20261221/logs", "fixwide": A / "memtree_20261224/fixwide/logs"}
out = []
for d, rs in idx.items():
    base = roots.get(d, A / d); fs = {}
    for f in base.rglob("*.log.gz"): fs[f.name] = f; fs[f.name[:-7]] = f
    for f in base.rglob("*.gz"): fs.setdefault(f.name, f)
    for r in rs:
        f = fs.get(r["name"])
        if not f: continue
        seg = []; cur = None
        try:
            for l in gzip.open(f, "rt", errors="replace"):
                if "sub-MIP" in l: continue
                if m := R.match(l): cur = (float(m[2]), float(m[3]), float(m[4]), m[5], m[6] == "true")
                elif l.startswith("MIP: restart ") or l.startswith("TRSTAT: tree start"):
                    if cur: seg.append(cur)
                    cur = None
        except (EOFError, OSError): continue
        if cur: seg.append(cur)
        out.append(dict(problem=r["problem"], dir=d, T=r["T"], n=r["n"], seg=seg))
json.dump(out, open("flips.json", "w"))
def tab(name, X):
    G = defaultdict(list)
    for r in X: G[r["problem"]].append(r)
    print(f"\n## {name}: {len(X)} 本 {len(G)} 問、判定の行がある問題 {sum(any(r['seg'] for r in v) for v in G.values())}")
    for lab, fn in (("0.42 C", lambda c, k: .42 * c), ("初回だけ 0.42 C", lambda c, k: .42 * c if k == "estimated" else c), ("0.8 C", lambda c, k: .8 * c), ("0.1 C", lambda c, k: .1 * c)):
        hit = {}
        for p, v in G.items():
            h = [any(not s[4] and s[0] * s[1] >= fn(s[2], s[3]) for s in r["seg"]) for r in v]
            if 2 * sum(h) >= len(h) and any(h): hit[p] = v
        ge = [p for p in hit if S.median(r["T"] for r in hit[p]) >= 10]
        print(f"- {lab}: 見送り→再スタートに変わる問題 {len(hit)} (求解 10 秒以上 {len(ge)}): {', '.join(sorted(ge))}")
tab("fixwide", [r for r in out if r["dir"] == "fixwide"]); tab("gapsplit", [r for r in out if r["dir"] == "gapsplit"]); tab("ほか", [r for r in out if r["dir"] not in ("fixwide", "gapsplit")])
