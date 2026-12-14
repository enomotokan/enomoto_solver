#!/usr/bin/env python3
"""ALNSARM の集計。res_s*_{600,60}.jsonl を読み、def と a (ENOMOTO_MIP_ALNS_ARMS=cdlpm) を
(問題, 種, スレッド数, 制限時間) ごとに比べる。

見るもの: 可行解の目的値・primal integral (trace から)・解き終わるまでの時間・腕ごとの calls。
a の新しい腕 (crossover/dins/lbranch/proximity/mutation) の calls が 0 の組は「比べになっていない」に数える。

使い方: python3 agg.py [600|60 ...]
"""
import ast, glob, json, math, re, sys
from collections import defaultdict

# 分担ごとのビルド。2c4308774 (組めない近傍は off にする) を含むかどうかで分ける。
BUILD = {0: "2c4308774", 4: "2c4308774", 7: "2c4308774", 1: "f72b6a77f", 2: "f72b6a77f", 3: "ff7575b52", 5: "ff7575b52", 6: "f72b6a77f"}
FIXED = {"2c4308774": True, "ff7575b52": True, "f72b6a77f": False}
NEW = ["crossover", "dins", "lbranch", "proximity", "mutation"]


def lit(v):
    if isinstance(v, str):
        try:
            return ast.literal_eval(v)
        except Exception:
            return v
    return v


def arms(alns):
    """ALNS-CP arms 行を名前ごとに足し合わせる (1 回の solve に複数行あることがある)。"""
    tot = defaultdict(lambda: [0, 0, 0.0])
    for line in alns or []:
        if not line.startswith("ALNS-CP arms"):
            continue
        for name, c, i, w in re.findall(r"(\w+) (\d+)/(\d+)/([\d.]+)", line.split(":", 1)[1]):
            t = tot[name]
            t[0] += int(c); t[1] += int(i); t[2] += float(w)
    return dict(tot)


def load(tl):
    rows = []
    for f in sorted(glob.glob(f"res_s*_{int(tl)}.jsonl")):
        shard = int(re.match(r"res_s(\d+)_", f).group(1))  # 行の shard 欄は当てにならない (常に 0)
        for l in open(f):
            r = json.loads(l)
            res = r.get("result") or {}
            o = lit(res.get("objective"))
            rows.append(dict(
                problem=r["problem"], cfg=r["cfg"], seed=r["seed"], tl=float(r["tl"]), shard=shard,
                status=res.get("status", "crash"), obj=o if isinstance(o, (int, float)) and math.isfinite(o) else None,
                bound=lit(res.get("bound")), time=lit(res.get("time")), trace=lit(res.get("trace")) or [],
                arms=arms(r.get("alns")),
            ))
    return rows


def sense_of(runs):
    # 最大化なら限界が目的値より上に来る
    for r in runs:
        b, o = r["bound"], r["obj"]
        if isinstance(b, (int, float)) and math.isfinite(b) and o is not None and b > o + 1e-6 * max(1, abs(o)):
            return -1
    return 1


def pint(trace, tl, best, sense):
    """primal integral (gap 関数 |z-z*|/max(|z|,|z*|)、解のない間は 1) を [0,tl] で積分。"""
    if best is None:
        return None
    acc, t0, g = 0.0, 0.0, 1.0
    for t, z in trace:
        t = min(float(t), tl)
        acc += g * (t - t0); t0 = t
        z = float(z)
        g = 0.0 if abs(z - best) <= 1e-9 * max(1, abs(best)) else abs(z - best) / max(abs(z), abs(best), 1e-9)
    acc += g * (tl - t0)
    return acc


def main(tl):
    tl = float(tl)
    rows = load(tl)
    by = defaultdict(dict)
    for r in rows:
        th = r["cfg"].split("_")[1]
        by[(r["problem"], r["seed"], th)][r["cfg"].split("_")[0]] = r
    print(f"== 制限 {tl} 秒: 行 {len(rows)}、組 {len(by)}")
    stat = defaultdict(lambda: defaultdict(int))
    pis = defaultdict(lambda: [0.0, 0.0, 0])
    diffs = []
    for (p, s, th), d in sorted(by.items()):
        if "def" not in d or "a" not in d:
            continue
        D, A = d["def"], d["a"]
        fixed = FIXED.get(BUILD.get(A["shard"]), None)
        key = (th, "修正後" if fixed else "修正前" if fixed is False else "不明")
        st = stat[key]
        st["組"] += 1
        if D["status"] == "crash" or A["status"] == "crash":
            st["crash"] += 1; continue
        newcalls = sum(A["arms"].get(n, [0])[0] for n in NEW)
        if newcalls == 0:
            st["比べになっていない"] += 1
            continue
        sense = sense_of([D, A])
        objs = [x["obj"] for x in (D, A) if x["obj"] is not None]
        best = min(objs, key=lambda v: sense * v) if objs else None
        pd, pa = pint(D["trace"], tl, best, sense), pint(A["trace"], tl, best, sense)
        if pd is not None:
            pis[key][0] += pd; pis[key][1] += pa; pis[key][2] += 1
        both_opt = D["status"] == "optimal" and A["status"] == "optimal"
        if both_opt:
            st["両方 optimal"] += 1
            ratio = (A["time"] + 1) / (D["time"] + 1)
            if ratio > 1.2: st["a が遅い (>1.2 倍)"] += 1
            elif ratio < 1 / 1.2: st["a が速い (>1.2 倍)"] += 1
            continue
        if D["obj"] is None and A["obj"] is None:
            st["両方 解なし"] += 1; continue
        if D["obj"] is None: st["a だけ 解あり"] += 1
        elif A["obj"] is None: st["def だけ 解あり"] += 1
        else:
            c = sense * (A["obj"] - D["obj"])
            tol = 1e-6 * max(1, abs(D["obj"]))
            st["a が良い" if c < -tol else "a が悪い" if c > tol else "同じ"] += 1
        diffs.append((p, th, key[1], D["status"], A["status"], D["obj"], A["obj"], pd, pa,
                      {n: A["arms"].get(n, [0, 0])[:2] for n in ["rins", "random", "graph"] + NEW}))
    for key in sorted(stat):
        pi = pis[key]
        print(f"-- {key[0]} {key[1]}: " + ", ".join(f"{k} {v}" for k, v in stat[key].items())
              + (f" | primal integral 合計 def {pi[0]:.1f} / a {pi[1]:.1f} ({pi[2]} 組)" if pi[2] else ""))
    print("-- 両方 optimal でない組 (問題 スレッド ビルド 状態 def/a 目的値 def/a PI def/a | a の腕 calls/improved)")
    for x in diffs:
        p, th, b, sd, sa, od, oa, pd, pa, am = x
        f = lambda v: "-" if v is None else f"{v:.6g}"
        print(f"   {p} {th} {b} {sd}/{sa} {f(od)}/{f(oa)} PI {f(pd)}/{f(pa)} | "
              + " ".join(f"{n[:4]} {c}/{i}" for n, (c, i) in am.items()))


if __name__ == "__main__":
    for tl in sys.argv[1:] or ["600", "60"]:
        main(tl)
