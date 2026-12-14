"""LCGNBR の計測の集計: python analysis/lcgnbr_20261213/analyze.py [600|60 ...]。
res_s*_<秒>.jsonl (分担 0〜7、種 1) を読み、スレッド数ごとに def と k を比べる。
- 解けた数、両方解けた問題の時間の幾何平均 (1 秒ずらし)、時間が 10% 以上違う問題の数。
- primal integral (Berthold の primal gap を 0〜tl で積分して tl で割る。基準は同じ問題の全部の行 (60 秒・600 秒の両方) の一番良い値)。
- 時間切れの問題の暫定解の勝ち負け (相対差 1e-6 より大きいとき)。
- 最適と言った値の食い違い (同じ問題で 1e-6 を超えて違うもの)。
- k の lcgnbr の腕の呼ばれた回数・改善した回数、情報を見に行った回の分け。"""
import glob, json, math, re, sys
from collections import defaultdict
from pathlib import Path
D = Path(__file__).resolve().parent
TLS = [int(x) for x in sys.argv[1:]] or [600, 60]


def load(tl):
    R = {}
    for f in sorted(glob.glob(str(D / f"res_s*_{tl}.jsonl"))):
        for l in open(f):
            r = json.loads(l)
            R[(r["problem"], r["cfg"])] = r
    return R


ALL = {tl: load(tl) for tl in (600, 60)}
SENSE = {}
BEST = defaultdict(lambda: None)
for tl, R in ALL.items():
    for (p, c), r in R.items():
        res = r["result"]
        o = res.get("objective")
        tr = res.get("trace") or []
        if isinstance(o, (int, float)) and tr:
            # 履歴の値は run.py で目的値と符号を合わせてある。最大化かどうかは最初と最後の値の動きで見る
            if len(tr) >= 2 and tr[-1][1] != tr[0][1]:
                SENSE[p] = 1 if tr[-1][1] < tr[0][1] else -1
for tl, R in ALL.items():
    for (p, c), r in R.items():
        o = r["result"].get("objective")
        if isinstance(o, (int, float)):
            s = SENSE.get(p, 1)
            if BEST[p] is None or s * o < s * BEST[p]:
                BEST[p] = o


def gap(z, b):
    if z is None or b is None:
        return 1.0
    if abs(z - b) < 1e-9:
        return 0.0
    if z * b < 0:
        return 1.0
    return abs(z - b) / max(abs(z), abs(b))


def pint(r, tl):
    res = r["result"]
    tr = res.get("trace") or []
    b = BEST[r["problem"]]
    end = min(float(res.get("time") or tl), tl)
    t0, g, acc = 0.0, 1.0, 0.0
    for t, z in tr:
        t = min(t, end)
        acc += g * (t - t0)
        t0, g = t, gap(z, b)
    acc += g * (end - t0)
    if res.get("status") != "optimal":
        acc += g * (tl - end)
    return acc / tl


def solved(r):
    return r["result"].get("status") in ("optimal", "infeasible")


def arms(r):
    calls = imp = 0
    why = None
    for l in r.get("alns") or []:
        m = re.search(r"lcgnbr (\d+)/(\d+)/", l)
        if m:
            calls, imp = int(m.group(1)), int(m.group(2))
        m = re.search(r"1T engine none (\d+) tainted (\d+) no conflicts (\d+), 4T copy none (\d+), usable (\d+)", l)
        if m:
            why = [int(x) for x in m.groups()]
    return calls, imp, why


for tl in TLS:
    R = ALL[tl]
    probs = sorted({p for p, _ in R})
    print(f"== {tl} 秒 ({len(probs)} 問、{len(R)} 行、crash {sum(1 for r in R.values() if str(r['result'].get('status')).startswith('crash'))})")
    for th in ("t1", "t4"):
        a, b = f"def_{th}", f"k_{th}"
        both = [p for p in probs if (p, a) in R and (p, b) in R]
        sa = sum(solved(R[(p, a)]) for p in both)
        sb = sum(solved(R[(p, b)]) for p in both)
        bs = [p for p in both if solved(R[(p, a)]) and solved(R[(p, b)])]
        lg = lambda c: math.exp(sum(math.log(float(R[(p, c)]["result"]["time"]) + 1) for p in bs) / max(1, len(bs))) - 1
        fa = sum(1 for p in bs if float(R[(p, b)]["result"]["time"]) + 1 < 0.9 * (float(R[(p, a)]["result"]["time"]) + 1))
        sl = sum(1 for p in bs if float(R[(p, a)]["result"]["time"]) + 1 < 0.9 * (float(R[(p, b)]["result"]["time"]) + 1))
        pa = sum(pint(R[(p, a)], tl) for p in both) / len(both)
        pb = sum(pint(R[(p, b)], tl) for p in both) / len(both)
        pw = sum(1 for p in both if pint(R[(p, b)], tl) < pint(R[(p, a)], tl) - 1e-3)
        pl = sum(1 for p in both if pint(R[(p, a)], tl) < pint(R[(p, b)], tl) - 1e-3)
        win = lose = 0
        for p in both:
            ra, rb_ = R[(p, a)]["result"], R[(p, b)]["result"]
            if ra.get("status") == "optimal" and rb_.get("status") == "optimal":
                continue
            s = SENSE.get(p, 1)
            oa, ob = ra.get("objective"), rb_.get("objective")
            if oa is None and ob is None:
                continue
            if oa is None:
                win += 1
            elif ob is None:
                lose += 1
            elif s * (oa - ob) > 1e-6 * max(1, abs(oa)):
                win += 1
            elif s * (ob - oa) > 1e-6 * max(1, abs(oa)):
                lose += 1
        calls = sum(arms(R[(p, b)])[0] for p in both)
        imp = sum(arms(R[(p, b)])[1] for p in both)
        used = sum(1 for p in both if arms(R[(p, b)])[0] > 0)
        why = [0] * 5
        for p in both:
            w = arms(R[(p, b)])[2]
            if w:
                why = [x + y for x, y in zip(why, w)]
        print(f"  {th}: {len(both)} 問  解けた def {sa} / k {sb}  両方解けた {len(bs)} 問の時間の幾何平均 def {lg(a):.1f} / k {lg(b):.1f} 秒 (k が 10% 以上速い {fa}・遅い {sl})")
        print(f"      primal integral の平均 def {pa:.4f} / k {pb:.4f} (k が良い {pw}・悪い {pl})  時間切れの暫定解 k の勝ち {win}・負け {lose}")
        print(f"      lcgnbr: 呼ばれた {calls} 回 (うち改善 {imp})、呼ばれた問題 {used} 問。見に行った回の分け [1T 探索役なし, tainted, 衝突 0, 4T 写しなし, 使えた] = {why}")
    # 最適と言った値の食い違い
    bad = []
    for p in probs:
        vals = [(c, R[(p, c)]["result"].get("objective")) for c in ("def_t1", "k_t1", "def_t4", "k_t4") if (p, c) in R and R[(p, c)]["result"].get("status") == "optimal"]
        v = [x for _, x in vals if isinstance(x, (int, float))]
        if v and max(v) - min(v) > 1e-6 * max(1, abs(v[0])):
            bad.append((p, vals))
    print(f"  最適と言った値の食い違い: {bad if bad else 'なし'}")
    # 差の大きい問題 (primal integral の差が 0.02 以上)
    for th in ("t1", "t4"):
        a, b = f"def_{th}", f"k_{th}"
        rows = []
        for p in probs:
            if (p, a) in R and (p, b) in R:
                d = pint(R[(p, b)], tl) - pint(R[(p, a)], tl)
                if abs(d) >= 0.02:
                    ra, rb_ = R[(p, a)]["result"], R[(p, b)]["result"]
                    rows.append((d, p, ra.get("objective"), rb_.get("objective"), float(ra.get("time") or 0), float(rb_.get("time") or 0), arms(R[(p, b)])[:2]))
        rows.sort()
        print(f"  {th} の primal integral の差が 0.02 以上 (k − def、負が k の良い方): {len(rows)} 問")
        for d, p, oa, ob, ta, tb, ar in rows:
            print(f"    {p:28s} {d:+.3f}  暫定解 def {oa} / k {ob}  時間 {ta:.0f} / {tb:.0f}  lcgnbr 呼/改 {ar[0]}/{ar[1]}")
