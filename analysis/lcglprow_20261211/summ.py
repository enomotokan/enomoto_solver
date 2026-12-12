"""LCGLPROW の集計: python analysis/lcglprow_20261211/summ.py [res_s*.jsonl ...]   (引数がなければ res_s*.jsonl を全部)
- (組, スレッド) ごとに、腕 rc・rcre を def と比べる: 両方そろった (問題, 種) で、ずらし 1 秒の幾何平均の比 (解けない回は上限で数える) と
  95% 区間、解けた数、食い違い (両方 optimal で目的値が違う、optimal と infeasible の衝突)、ノード数の比 (両方 optimal の幾何平均)。
- 1.25 倍超の遅れ・0.8 倍未満の速さの問題も出す。
- LINLEARN_EXT の和 (入れた行・重なり・矛盾・締め・締め直し) と、締めか矛盾が 1 回でもあった問題。"""
import collections, glob, json, math, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent
files = sys.argv[1:] or sorted(glob.glob(str(D / "res_s*.jsonl")))
R = {}
for f in files:
    for l in open(f):
        if l.strip():
            r = json.loads(l); R[(r["set"], r["threads"], r["problem"], r["cfg"], r["seed"])] = r
def st(r): return r["result"].get("status")
def t(r): return min(r["result"]["time"], r["tl"]) if st(r) in ("optimal", "infeasible") else r["tl"]
EK = ["added", "dup", "conflicts", "tightened", "retargets"]
def ext(r):
    s = collections.Counter()
    for l in r["result"].get("ext") or []:
        f = l.split()[1:]
        for i in range(0, len(f) - 1, 2):
            if f[i] in EK: s[f[i]] += int(f[i + 1])
    return s
for g, th in sorted({(k[0], k[1]) for k in R}):
    print(f"== 組 {g} {th}T")
    for c in ("def", "rc", "rcre"):
        keys = [(p, s) for gg, tt, p, cc, s in R if (gg, tt, cc) == (g, th, c) and (g, th, p, "def", s) in R]
        if not keys: continue
        lr, nr, bad, slow, fast = [], [], [], [], []
        sol = [0, 0]; E = collections.Counter(); used = set()
        for p, s in keys:
            a, b = R[(g, th, p, "def", s)], R[(g, th, p, c, s)]
            lr.append(math.log((t(b) + 1) / (t(a) + 1)))
            sol[0] += st(a) in ("optimal", "infeasible"); sol[1] += st(b) in ("optimal", "infeasible")
            if st(a) == st(b) == "optimal":
                x, y = a["result"]["objective"], b["result"]["objective"]
                if abs(x - y) > 1e-6 * max(1, abs(x)): bad.append(p)
                nr.append(math.log((b["result"]["nodes"] + 1) / (a["result"]["nodes"] + 1)))
            if {st(a), st(b)} == {"optimal", "infeasible"}: bad.append(p)
            x = (t(b) + 1) / (t(a) + 1)
            if x > 1.25: slow.append(f"{p} {x:.2f}")
            if x < 0.8: fast.append(f"{p} {x:.2f}")
            e = ext(b); E += e
            if e["tightened"] or e["conflicts"]: used.add(p)
        n = len(lr); m = sum(lr) / n; se = (sum((x - m) ** 2 for x in lr) / max(1, n - 1) / n) ** 0.5
        print(f"{c}: 回 {n} 比 {math.exp(m):.3f} [{math.exp(m - 1.96 * se):.3f}, {math.exp(m + 1.96 * se):.3f}] 解けた {sol[0]} → {sol[1]} "
              f"食い違い {bad} ノード比 {math.exp(sum(nr) / len(nr)) if nr else float('nan'):.3f}")
        if c != "def":
            print(f"  遅い {slow}\n  速い {fast}")
            print(f"  LINLEARN_EXT 和: " + " ".join(f"{k} {E[k]}" for k in EK) + f" 締めか矛盾のあった問題 {sorted(used)}")
