"""LCGLPARM の比べの集計: python analysis/lcglparm_20261213/summ.py [res_s*.jsonl ...] > summ.md
- (集合, スレッド数) ごとに、解けた数 (def → lpa) と秒の比 (lpa / def、ずらし 10 秒の幾何平均。解けなかった回は上限の秒) を出す。
- 問題ごとに、def と lpa の秒・状態と、lpa の腕ごとの選ばれた回数・成果・手間 (LCGLPARM: の行の和。種があれば種ごと) と途中の段の LP の数えを出す。"""
import json, math, sys
from collections import defaultdict
from pathlib import Path
D = Path(__file__).resolve().parent
files = [Path(x) for x in sys.argv[1:]] or sorted(D.glob("res_s*.jsonl"))
rows = []
for f in files:
    for l in f.read_text().splitlines():
        if l.strip():
            rows.append(json.loads(l))
by = {}
for r in rows:
    arm, th = r["cfg"].split("_")
    by[(r["set"], th, r["problem"], r["seed"], arm)] = r


def secs(r):
    s = r["result"]
    if s.get("status") == "optimal" or s.get("status") == "infeasible":
        return float(s.get("time") or r["tl"])
    return float(r["tl"])


def solved(r):
    return r["result"].get("status") in ("optimal", "infeasible")


def lsum(r):
    a = {"nolp": [0, 0.0, 0.0], "lp": [0, 0.0, 0.0]}
    lp = [0] * 5 + [0.0]
    closed = []
    for x in r["result"].get("lparm") or []:
        for k in a:
            a[k][0] += x[k]["n"]; a[k][1] += x[k]["gain"]; a[k][2] += x[k]["ticks"]
        nl = x["node_lp"]
        for i, k in enumerate(["calls", "proofs", "noproof", "below", "other"]):
            lp[i] += nl[k]
        lp[5] += nl["ticks"]
        if x.get("closed_by"):
            closed.append(x["closed_by"])
    return a, lp, closed


print("# LCGLPARM の比べ (lpa = ENOMOTO_MIP_LCGLPARM=1、def = 既定)\n")
print("## 1. 集合ごと\n")
print("| 集合 | スレッド | 組 | 解けた (def → lpa) | 秒の比 lpa / def (ずらし 10 秒の幾何平均) | 速い / 遅い (1 割を越えて) |")
print("|---|---|---|---|---|---|")
groups = defaultdict(list)
for (st, th, p, sd, arm), r in by.items():
    if arm == "def" and (st, th, p, sd, "lpa") in by:
        groups[(st, th)].append((p, sd, r, by[(st, th, p, sd, "lpa")]))
for (st, th), xs in sorted(groups.items()):
    nd = sum(solved(a) for _, _, a, _ in xs); nl = sum(solved(b) for _, _, _, b in xs)
    lr = [math.log((secs(b) + 10) / (secs(a) + 10)) for _, _, a, b in xs]
    fast = sum(1 for v in lr if v < math.log(1 / 1.1)); slow = sum(1 for v in lr if v > math.log(1.1))
    print(f"| {st} | {th} | {len(xs)} | {nd} → {nl} | {math.exp(sum(lr) / len(lr)):.3f} | {fast} / {slow} |")
print("\n## 2. 問題ごと (lpa の腕: 回数 n・成果 g・手間 tk (1e9))\n")
print("| 集合 | スレッド | 問題 | 種 | def 秒 | lpa 秒 | nolp n / g / tk | lp n / g / tk | 途中の LP 呼んだ / 証明 / 証明なし / 未満 / ほか / 手間 (1e9) | 閉じた腕 |")
print("|---|---|---|---|---|---|---|---|---|---|")


def st_s(r):
    s = r["result"].get("status")
    return f"{secs(r):.1f}" if solved(r) else f"({s} {secs(r):.0f})"


for (st, th), xs in sorted(groups.items()):
    for p, sd, a, b in sorted(xs, key=lambda x: (x[0], x[1])):
        arms, lp, closed = lsum(b)
        f = lambda v: f"{v[0]} / {v[1]:.3g} / {v[2] * 1e-9:.3g}"  # noqa: E731
        print(f"| {st} | {th} | {p} | {sd} | {st_s(a)} | {st_s(b)} | {f(arms['nolp'])} | {f(arms['lp'])} | "
              f"{lp[0]} / {lp[1]} / {lp[2]} / {lp[3]} / {lp[4]} / {lp[5] * 1e-9:.3g} | {','.join(closed) or '-'} |")
print("\n## 3. 腕の選びの合計 (lpa の回の和)\n")
print("| 集合 | スレッド | nolp の回数 | lp の回数 | lp の割合 (回数) | nolp の手間 (1e9) | lp の手間 (1e9) | lp が多かった問題 (回数で過半) |")
print("|---|---|---|---|---|---|---|---|")
for (st, th), xs in sorted(groups.items()):
    n0 = n1 = 0; t0 = t1 = 0.0; maj = []
    for p, sd, a, b in xs:
        arms, _, _ = lsum(b)
        n0 += arms["nolp"][0]; n1 += arms["lp"][0]; t0 += arms["nolp"][2]; t1 += arms["lp"][2]
        if arms["lp"][0] > arms["nolp"][0]:
            maj.append(f"{p}#{sd}")
    print(f"| {st} | {th} | {n0} | {n1} | {n1 / max(1, n0 + n1):.2f} | {t0 * 1e-9:.3g} | {t1 * 1e-9:.3g} | {', '.join(sorted(set(maj))) or '-'} |")
