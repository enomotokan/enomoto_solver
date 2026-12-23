"""conflevels: 数えの 2 腕 (clcnt_all = 上限なし / clcnt_def) の割合と比。python3 arm_ana.py。数えは 4 本並べて回し、診断も入っているので、秒の比は目安だけ。"""
import glob, gzip, json, math, random
from pathlib import Path
D = Path(__file__).resolve().parent
R = {}
for f in glob.glob(str(D / "res_count*.jsonl")):
    for r in map(json.loads, open(f)): R[r["tag"], r["problem"]] = r["result"]
ps = sorted({p for _, p in R})
def tab(tag, p):
    t = {}
    for l in gzip.open(D.parent / "logs" / f"{tag}_{p}_s1_ours.log.gz", "rt", errors="replace"):
        if l.startswith("CONFLEV "):
            _, e, ax, js = l.split(" ", 3)
            if ax == "1":
                for k, v in json.loads(js).items(): t[int(k)] = [a + b for a, b in zip(t.get(int(k), [0] * 8), v)]
    return t
T = {p: tab("clcnt_all", p) for p in ps}
def g(p, ks, f): return sum(f(T[p][k]) for k in ks if k in T[p])
F = {"節": lambda r: r[3], "使われ": lambda r: r[6] + r[7], "矛盾": lambda r: r[6], "解析の項": lambda r: r[1], "見た文字": lambda r: r[5], "解析の秒": lambda r: r[2] / 1e9}
for nm, q in (("全問", ps), ("timtab1 を除く", [p for p in ps if p != "timtab1"]), ("timtab1・nw04 を除く", [p for p in ps if p not in ("timtab1", "nw04")])):
    print(f"- {nm}: need ごとの割合 (1〜3 / 4〜5 / 6〜10 / 11 以上): " + "; ".join(f"{n} " + " / ".join(f"{100*sum(g(p, k, f) for p in q)/sum(g(p, range(1,10), f) for p in q):.2f}%" for k in (range(1,4), range(4,6), [6], range(7,10))) for n, f in F.items()))
gain = [(g(p, range(6, 10), F["使われ"]), p) for p in ps]; s = sum(x for x, _ in gain)
print("- need 6 以上の使われた回数の多い問題:", ", ".join(f"{p} {x} ({100*x/s:.0f}%)" for x, p in sorted(gain, reverse=True)[:6]))
d = {}
for p in ps:
    a, b = R["clcnt_all", p], R["clcnt_def", p]
    same = a["nodes"] == b["nodes"] and a["status"] == b["status"]
    tl = lambda r: r["time"] if r["status"] == "optimal" else 120
    d[p] = (math.log((tl(a) + 10) / (tl(b) + 10)), same, a, b)
def boot(xs):
    random.seed(1); m = sorted(sum(random.choices(xs, k=len(xs))) / len(xs) for _ in range(4000))
    return f"{math.exp(sum(xs)/len(xs)):.3f} [{math.exp(m[100]):.3f}, {math.exp(m[3899]):.3f}] (n {len(xs)})"
print("- 秒の比 all/def (目安):", boot([v[0] for v in d.values()]), "; 同じ道筋を 1 と数えて", boot([0 if v[1] else v[0] for v in d.values()]), "; 同じ道筋の組だけ", boot([v[0] for v in d.values() if v[1]]))
nd = [(math.log(v[2]["nodes"] / v[3]["nodes"]), p) for p, v in d.items() if not v[1] and v[2]["status"] == v[3]["status"] == "optimal" and min(v[2]["nodes"], v[3]["nodes"]) > 0]
print("- 両腕とも解けて道筋の違う問題のノード数の比:", boot([x for x, _ in nd]), " 減った", sum(x < 0 for x, _ in nd), "増えた", sum(x > 0 for x, _ in nd))
print("- 比の大きい同じ道筋の組:", ", ".join(f"{p} {v[3]['time']:.1f}→{v[2]['time']:.1f}" for p, v in d.items() if v[1] and abs(v[0]) > .1))
