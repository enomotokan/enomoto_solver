#!/usr/bin/env python3
"""案 A' (ENOMOTO_T_DUAL_TOL_NOISE=16) の比べを集計する。

使い方: python3 sum_noise.py res_a.jsonl [res_b.jsonl ...]
  複数の結果 (種違い) を渡すと、問題ごとに種を平均してから比を出す。
  札は noise_def (基準) と noise_n16 (案)。時間切れは制限秒に切る。

出すもの:
  - (秒+10) の比 n16/def の幾何平均と 95% 区間 (問題を引き直すブートストラップ、2 万回)
  - 同じ道筋を 1 と数えた比: 状態・節点数・目的値が同じ行は比 1 とみなす
    (同じ道筋なら秒の差は計測のゆらぎなので)
  - mc11・timtab1・noswot を除いた比 (ゆらぎの大きい 3 問)
  - 解けた数、目的値の食い違い、大きく動いた問題
"""
import json, math, random, sys

A, B = "noise_def", "noise_n16"
NOISY = {"mc11", "timtab1", "noswot"}


def load(paths):
    d = {}
    for path in paths:
        for line in open(path):
            r = json.loads(line)
            d.setdefault((r["problem"], r["seed"]), {})[r["tag"]] = r
    return d


def same_path(a, b):
    ra, rb = a["result"], b["result"]
    if ra["status"] != rb["status"] or ra.get("nodes") != rb.get("nodes"):
        return False
    oa, ob = ra.get("objective"), rb.get("objective")
    if oa is None or ob is None:
        return oa == ob
    return abs(oa - ob) <= 1e-9 * max(1.0, abs(oa))


def ci(vals, reps=20000):
    n = len(vals)
    random.seed(0)
    bs = sorted(sum(random.choice(vals) for _ in range(n)) / n for _ in range(reps))
    return math.exp(sum(vals) / n), math.exp(bs[int(0.025 * reps)]), math.exp(bs[int(0.975 * reps)])


def main(paths):
    d = load(paths)
    per = {}  # 問題 -> [(log 比, 同じ道筋なら 0 にした log 比)]
    solved = {A: 0, B: 0}
    mism, moves, nsame = [], [], 0
    for (p, s), v in sorted(d.items()):
        if A not in v or B not in v:
            continue
        a, b = v[A], v[B]
        tl = a["tl"]
        ta, tb = min(a["result"]["time"], tl), min(b["result"]["time"], tl)
        for t, r in ((A, a), (B, b)):
            solved[t] += r["result"]["status"] == "optimal"
        if a["result"]["status"] == "optimal" == b["result"]["status"]:
            oa, ob = a["result"]["objective"], b["result"]["objective"]
            if abs(oa - ob) > 1e-6 * max(1.0, abs(oa)):
                mism.append((p, s, oa, ob))
        x = math.log((tb + 10) / (ta + 10))
        sp = same_path(a, b)
        nsame += sp
        per.setdefault(p, []).append((x, 0.0 if sp else x))
        moves.append((x, p, s, a["result"]["status"], ta, b["result"]["status"], tb))
    lr = {p: sum(x for x, _ in v) / len(v) for p, v in per.items()}
    ls = {p: sum(y for _, y in v) / len(v) for p, v in per.items()}
    npair = sum(len(v) for v in per.values())
    print(f"問題 {len(per)}、組 {npair} (同じ道筋 {nsame})")
    print("比 n16/def (秒+10): %.3f [%.3f, %.3f]" % ci(list(lr.values())))
    print("同じ道筋を 1 と数えた比: %.3f [%.3f, %.3f]" % ci(list(ls.values())))
    print("mc11・timtab1・noswot を除いた比: %.3f [%.3f, %.3f]" % ci([x for p, x in lr.items() if p not in NOISY]))
    print(f"解けた数: def {solved[A]}、n16 {solved[B]}")
    print("目的値の食い違い:", mism if mism else "なし")
    moves.sort()
    print("大きく動いた問題 (比、def 状態 秒、n16 状態 秒):")
    for x, p, s, sa, ta, sb, tb in moves[:6] + moves[-6:]:
        print(f"  {p:22s} 種 {s} {math.exp(x):.2f}  def {sa} {ta:.1f}  n16 {sb} {tb:.1f}")


if __name__ == "__main__":
    main(sys.argv[1:])
