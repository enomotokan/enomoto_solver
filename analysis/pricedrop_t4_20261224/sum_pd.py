#!/usr/bin/env python3
"""ENOMOTO_T_PRICE_DROP=1 (入、札 pd_on) と既定 (切、札 pd_off) の比べを集計する。

使い方: python3 sum_pd.py res_a.jsonl [res_b.jsonl ...]
  複数の結果 (種違い) を渡すと、問題ごとに種を平均してから比を出す。時間切れは制限秒に切る。
  入の腕のログ (../dynparam_20261223/logs/pd_on_<問題>_s<種>_t<T>_ours.log.gz) の
  「PRICEDROP: ... small rho rows kept N」を読む。行がなければ「不明」(0 とはみなさない)。

出すもの (95% 区間は問題を引き直すブートストラップ 2 万回、乱数の種 0):
  - (秒+10) の比 入/切
  - 同じ道筋を 1 と数えた比: 状態・節点数・目的値が同じ組は比 1
  - 入の kept が 0 の組を 1 と数えた比 (kept 0 なら 2 腕の動きは分かれていないので、差は揺れだけ)
  - 入の kept が 0 の組を除いた比
  - mc11・timtab1・noswot を除いた比
  - 解けた数、目的値の食い違い、大きく動いた問題
"""
import gzip, json, math, random, re, sys
from pathlib import Path

A, B = "pd_off", "pd_on"
NOISY = {"mc11", "timtab1", "noswot"}
LOGS = Path(__file__).resolve().parent.parent / "dynparam_20261223" / "logs"
RE = re.compile(r"PRICEDROP: pivot check failures (\d+) \(polish (\d+)\), dual solves with a failure (\d+), small rho rows kept (\d+)")


def kept(r):
    th = r.get("threads", 1)
    f = LOGS / f"{r['tag']}_{r['problem']}_s{r['seed']}{'' if th == 1 else '_t' + str(th)}_{r['solver']}.log.gz"
    if not f.exists():
        return None
    m = None
    with gzip.open(f, "rt", errors="replace") as fh:
        for line in fh:
            mm = RE.search(line)
            if mm:
                m = mm
    return int(m.group(4)) if m else None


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
    if n == 0:
        return float("nan"), float("nan"), float("nan")
    random.seed(0)
    bs = sorted(sum(random.choice(vals) for _ in range(n)) / n for _ in range(reps))
    return math.exp(sum(vals) / n), math.exp(bs[int(0.025 * reps)]), math.exp(bs[int(0.975 * reps)])


def mean(v):
    return sum(v) / len(v)


def main(paths):
    d = {}
    for path in paths:
        for line in open(path):
            r = json.loads(line)
            d.setdefault((r["problem"], r["seed"]), {})[r["tag"]] = r
    per = {}  # 問題 -> [(log 比, 同じ道筋なら 0, kept 0 なら 0, kept)]
    solved = {A: 0, B: 0}
    mism, moves = [], []
    nsame = nk0 = nunk = 0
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
        k = kept(b)
        nsame += sp
        nk0 += k == 0
        nunk += k is None
        per.setdefault(p, []).append((x, 0.0 if sp else x, 0.0 if k == 0 else x, k))
        moves.append((x, p, s, a["result"]["status"], ta, b["result"]["status"], tb, k))
    npair = sum(len(v) for v in per.values())
    print(f"問題 {len(per)}、組 {npair} (同じ道筋 {nsame}、入の kept 0 {nk0}、kept 不明 {nunk})")
    print("比 入/切 (秒+10): %.3f [%.3f, %.3f]" % ci([mean([e[0] for e in v]) for v in per.values()]))
    print("同じ道筋を 1 と数えた比: %.3f [%.3f, %.3f]" % ci([mean([e[1] for e in v]) for v in per.values()]))
    print("kept 0 の組を 1 と数えた比: %.3f [%.3f, %.3f]" % ci([mean([e[2] for e in v]) for v in per.values()]))
    kx = [mean([e[0] for e in v if e[3] != 0]) for v in per.values() if any(e[3] != 0 for e in v)]
    print(f"kept 0 の組を除いた比 ({len(kx)} 問): %.3f [%.3f, %.3f]" % ci(kx))
    print("mc11・timtab1・noswot を除いた比: %.3f [%.3f, %.3f]" % ci([mean([e[0] for e in v]) for p, v in per.items() if p not in NOISY]))
    print(f"解けた数: 切 {solved[A]}、入 {solved[B]}")
    print("目的値の食い違い:", mism if mism else "なし")
    moves.sort()
    print("大きく動いた問題 (比、切 状態 秒、入 状態 秒、入の kept):")
    for x, p, s, sa, ta, sb, tb, k in moves[:6] + moves[-6:]:
        print(f"  {p:22s} 種 {s} {math.exp(x):.2f}  切 {sa} {ta:.1f}  入 {sb} {tb:.1f}  kept {'不明' if k is None else k}")


if __name__ == "__main__":
    main(sys.argv[1:])
