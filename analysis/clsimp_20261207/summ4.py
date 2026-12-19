"""4 回目の集計 (bnatt の 2 問、種 1〜6): python analysis/clsimp_20261207/summ4.py res4_s0.jsonl res4_s1.jsonl → 標準出力。
- 時間: 腕ごとに種 1〜6 を並べる (解けなければ 300 秒、* を付ける)。
- 比: 同じ種どうしの比の対数を取り、平均と 95% 区間 (t 分布、自由度 n−1) を出して元に戻す (幾何平均と区間)。
  未解決は 300 秒として入れるので、未解決を含む比は真の比より 1 に寄る。
- 整理の手間 (CLSIMP の ticks)、縮めた文字、整理の利得 (gain_simp = 整理で触れた節が整理の後に使われた回数のうち、
  整理前の速さで見込める分を超えた分)、探索の利得 (gain_search = 新しく学んだ節が使われた回数)。種ごとの中央値と和。
- 誤答: optimal どうしの目的値の食い違い、optimal と infeasible の食い違い。"""
import json, math, statistics, sys
from collections import defaultdict
from pathlib import Path
D = Path(__file__).resolve().parent
FS = [Path(a) for a in sys.argv[1:]] or [D / "res4_s0.jsonl", D / "res4_s1.jsonl"]
R = {}
for f in FS:
    for ln in f.read_text().splitlines():
        if ln.strip():
            r = json.loads(ln)
            arm, th = r["cfg"].split("_")
            R[(r["problem"], th, arm, r["seed"])] = r
ARMS = ["def", "cls", "pa", "pacls"]
PROBS = sorted({k[0] for k in R})
SEEDS = sorted({k[3] for k in R})
DONE = ("optimal", "infeasible")
# t 分布の 97.5% 点 (自由度 1〜10)
T975 = [12.706, 4.303, 3.182, 2.776, 2.571, 2.447, 2.365, 2.306, 2.262, 2.228]


def tm(r):
    x = r["result"]
    return x["time"] if x["status"] in DONE else 300.0


def ci(v):
    """対数の比の列 → (幾何平均, 下, 上)。"""
    n = len(v)
    m = sum(v) / n
    if n < 2:
        return math.exp(m), float("nan"), float("nan")
    h = T975[min(n - 1, 10) - 1] * statistics.stdev(v) / math.sqrt(n)
    return math.exp(m), math.exp(m - h), math.exp(m + h)


print(f"時間 (秒、種 {SEEDS}、* は 300 秒で解けず)")
for th in ("t1", "t4"):
    for p in PROBS:
        for a in ARMS:
            s = []
            for sd in SEEDS:
                r = R.get((p, th, a, sd))
                s.append("-" if r is None else f"{tm(r):.1f}" + ("" if r["result"]["status"] in DONE else "*"))
            print(f"  {p:9s} {th} {a:5s} " + " ".join(f"{x:>7s}" for x in s))
print()
print("比 (同じ種どうし、幾何平均 [95% 区間]、n = 組の数)")
PAIRS = (("cls", "def"), ("pacls", "pa"), ("pa", "def"), ("pacls", "def"))
for th in ("t1", "t4"):
    for p in PROBS + ["(2 問まとめ)"]:
        cells = []
        for x, y in PAIRS:
            v = [math.log(tm(R[(q, th, x, sd)]) / tm(R[(q, th, y, sd)]))
                 for q in (PROBS if p.startswith("(") else [p]) for sd in SEEDS
                 if (q, th, x, sd) in R and (q, th, y, sd) in R]
            if v:
                g, lo, hi = ci(v)
                cells.append(f"{x}/{y} {g:.2f} [{lo:.2f}, {hi:.2f}] n={len(v)}")
        print(f"  {p:12s} {th}  " + "   ".join(cells))
print()
print("CLSIMP の数 (種ごとの中央値、括弧は種の和)")
K = ["calls", "shrunk", "shrunk_lits", "removed", "units", "pairs", "gain_simp", "gain_search"]
print(f"  {'':9s} {'':2s} {'arm':5s} " + " ".join(f"{k:>18s}" for k in K) + f" {'Gtick':>14s}")
for th in ("t1", "t4"):
    for p in PROBS:
        for a in ("cls", "pacls"):
            cs = [R[(p, th, a, sd)]["result"].get("clsimp") or {} for sd in SEEDS if (p, th, a, sd) in R]
            if not cs:
                continue
            cell = lambda k, f=1.0: f"{statistics.median(c.get(k, 0) for c in cs) / f:.6g} ({sum(c.get(k, 0) for c in cs) / f:.6g})"
            print(f"  {p:9s} {th} {a:5s} " + " ".join(f"{cell(k):>18s}" for k in K) + f" {cell('ticks', 1e9):>14s}")
print()
print("整理の利得 / 整理の Gtick と、探索の利得 / (解いた時間の秒) の目安 (種の和)")
for th in ("t1", "t4"):
    for p in PROBS:
        for a in ("cls", "pacls"):
            cs = [R[(p, th, a, sd)]["result"].get("clsimp") or {} for sd in SEEDS if (p, th, a, sd) in R]
            tk = sum(c.get("ticks", 0) for c in cs)
            gs = sum(c.get("gain_simp", 0) for c in cs)
            gq = sum(c.get("gain_search", 0) for c in cs)
            if tk:
                print(f"  {p:9s} {th} {a:5s} 整理の利得 {gs:.4g}、1 Gtick あたり {gs / tk * 1e9:.4g}。探索の利得 {gq:.4g} (整理の利得の {gq / max(gs, 1):.3g} 倍)")
print()
bad = []
for (p, th, a, sd), r in R.items():
    x = r["result"]
    for (p2, th2, a2, sd2), r2 in R.items():
        if p2 != p:
            continue
        y = r2["result"]
        if x["status"] == y["status"] == "optimal" and abs(x["objective"] - y["objective"]) > 1e-6 * max(1, abs(x["objective"])):
            bad.append((p, th, a, sd, x["objective"], th2, a2, sd2, y["objective"]))
        if {x["status"], y["status"]} == {"optimal", "infeasible"}:
            bad.append((p, th, a, sd, x["status"], th2, a2, sd2, y["status"]))
print("誤答 (組の数):", len(bad))
for b in bad[:10]:
    print("  ", b)
print("解けた数:", ", ".join(f"{th} {a}={sum(1 for (p, t, aa, sd), r in R.items() if t == th and aa == a and r['result']['status'] in DONE)}" for th in ("t1", "t4") for a in ARMS))
