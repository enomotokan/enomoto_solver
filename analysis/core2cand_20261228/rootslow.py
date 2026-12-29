"""役が根の間を何倍遅くするか: python3 rootslow.py resN.jsonl [基準の腕 def]。
根の LP の反復が同じで、最初の根 (再スタート前) のカットの回数も同じ組だけで、最後のカットの回が終わった時刻の比を見る。"""
import collections, gzip, json, math, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent; f = sys.argv[1]; ref = sys.argv[2] if len(sys.argv) > 2 else "def"
K = {(r["problem"], r["seed"], r["tag"]): r for r in map(json.loads, open(D / f))}; A = collections.defaultdict(list)
def look(p, s, t):
    r = K[p, s, t]; x = gzip.open(D / "logs" / f"{Path(f).stem}_{t}_{p}_s{s}_t{r['threads']}_{r['tl']:g}.log.gz", "rt", errors="replace").read()
    e = re.search(r"SHRINK root end: restart 0, t ([\d.]+)s", x); y = x[:e.start()] if e else x
    y = y[:m.start()] if (m := re.search(r"restart 1,", y)) else y
    lp = re.search(r"root LP work: [\d.]+ tick-s \((\d+) iters", y); c = re.findall(r"cut round (\d+): \d+ cuts[^\n]*\(([\d.]+)s\)\n", y)
    return (lp and lp[1], c[-1][0] if c else None), float(c[-1][1]) if c else 0.0, float(e[1]) if e else None
for p, s, t in K:
    if t != ref:
        (k0, a0, e0), (k1, a1, e1) = look(p, s, ref), look(p, s, t)
        if k0 == k1 and a0 >= 1.0:
            A[t].append(a1 / a0); print(p, s, t, "カット", k0[1], "回", a0, "→", a1, f"{a1 / a0:.2f}", "根の終わり", e0, "→", e1)
for t, v in A.items(): print(t, "比の相乗平均", round(math.exp(sum(map(math.log, v)) / len(v)), 3), len(v), "組、遅い", sum(x > 1 for x in v))
