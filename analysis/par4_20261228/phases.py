"""3 節の土台: python phases.py [結果の jsonl] → out/phases.txt
1 回の求解を 前処理 / 根の LP / 根の残り / 木 に分け、区間ごとの実時間と、動いていたスレッドの数 (CPU 秒 / 実時間) を出す。
区切り: 最初の切り口か根の LP の行 (結果の root_lp_time)、木の始まり (4T は「tree search with N threads」、1T は TRSTAT tree start)。
動いた数は 0.5 秒おきのプロセス全体の CPU 秒 ("P") から。n<1.5 は「ほぼ 1 本」だった秒。"""
import gzip, json, re, sys
from pathlib import Path
D = Path(__file__).resolve().parent
F = sys.argv[1] if len(sys.argv) > 1 else str(D / "out/res.jsonl")
R = {}
for l in open(F, encoding="utf-8"):
    r = json.loads(l)
    R[(r["p"], r["th"], r["seed"])] = r


def cpu(k):
    with gzip.open(D / f"out/logs/{k[0]}_t{k[1]}_s{k[2]}.cpu.gz", "rt") as f:
        return [(t, d["P"]) for t, d in json.load(f)]


def load(k):
    """(区間の名前 → [実時間, CPU 秒, n<1.5 の秒, n<2.5 の秒])"""
    lines = []
    for l in gzip.open(D / f"out/logs/{k[0]}_t{k[1]}_s{k[2]}.log.gz", "rt", errors="replace"):
        m = re.match(r"\s*([0-9.]+) (.*)", l)
        if m:
            lines.append((float(m[1]), m[2]))
    end = lines[-1][0]
    lcg = tree = rl = None
    for t, s in lines:
        if lcg is None and "LCGTHREAD: started" in s:
            lcg = t
        if tree is None and ("MIP: tree search with" in s or "TREEPAR: spawn at" in s):
            tree = t
        if rl is None and re.search(r"MIP: (root LP|cut round 0|ROOTLCG l: in the root LP)", s):
            rl = t
    ts = next((t for t, s in lines if "TRSTAT: tree start" in s), None)
    if tree is None:
        tree = ts
    return lines, end, lcg, rl, tree


def split(k):
    lines, end, lcg, rl, tree = load(k)
    r = R[k]["result"]
    a = lcg if lcg is not None else (rl or end)
    b = min(rl if rl is not None else a, end)
    a = min(a, b)
    c = tree if tree is not None else end
    cuts = [("前処理", 0, a), ("根のLP", a, b), ("根の残り", b, max(b, c)), ("木", max(b, c), end)]
    cp = cpu(k)
    o = {}
    for nm, x, y in cuts:
        w = [y - x, 0.0, 0.0, 0.0]
        for (t0, c0), (t1, c1) in zip(cp, cp[1:]):
            ov = min(t1, y) - max(t0, x)
            if ov <= 0 or t1 <= t0:
                continue
            n = (c1 - c0) / (t1 - t0)
            w[1] += n * ov
            w[2] += ov * (n < 1.5)
            w[3] += ov * (n < 2.5)
        o[nm] = w
    return o, r


if __name__ == "__main__":
    ps = list(dict.fromkeys(k[0] for k in R))
    print("| 問題 | 種 | T | 秒 | 状態 | ノード | 前処理 秒 (動いた数) | 根の LP | 根の残り | 木 | ほぼ 1 本の秒 (根 / 木) | 2 本以下の秒 (根 / 木) |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for p in ps:
        for s in ("1", "2", "3"):
            for t in ("1", "4"):
                k = (p, t, s)
                if k not in R:
                    continue
                o, r = split(k)
                c = [f"{v[0]:.1f} ({v[1] / v[0]:.1f})" if v[0] > 0.05 else "-" for v in o.values()]
                v = list(o.values())
                g = lambda i: f"{v[0][i] + v[1][i] + v[2][i]:.0f} / {v[3][i]:.0f}"
                print(f"| {p[:20]} | {s} | {t} | {r['time']:.1f} | {r['status'][:4]} | {r['nodes']} | " + " | ".join(c) + (f" | {g(2)} | {g(3)} |" if t == "4" else " | | |"))
