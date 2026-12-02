"""2 節の集計: res.jsonl (def・nocore・coreonly) から、解の寄与・下界の寄与・形どうしの比べを出す → 標準出力 (summ.txt に写す)。
- 3 形とも揃った問題だけを数える。読めない問題 (read_error・crash) は落とす。目的はすべて最小化 (確かめた: 下界 > 目的値の行はない)。
- 相対の隔たり gap(a, b) = |a - b| / max(|a|, |b|, 1)。
- 主の積分: 0..60 秒で、その時点の最良解と「3 形を通した最良の値」との相対の隔たり (解がなければ 1) を積む。最適を示して止まった後は 0。
- 双対の積分: 同じく、その時点の最良下界と「3 形を通した最良の下界」(最適が出ていればその値) との相対の隔たりを積む。
- 解の寄与: 改善解の行を部品名で数え、(1) 改善の回数、(2) 最後の (= 最良の) 解を出した部品、(3) 主の積分を減らした量 (解の行ごとに、その解から次の解までの隔たりの減りを時間で積む) を部品ごとに足す。
- 下界の寄与: 下界の行を部品名で数え、(1) 最後の下界を出した部品、(2) 下界の上げ幅 (直前の下界からの増分を最良下界との相対で測る) を部品ごとに足す。
python summ.py [res.jsonl]"""
import json, math, sys
from collections import defaultdict
from pathlib import Path

D = Path(__file__).resolve().parent
TAGS = ["def", "nocore", "coreonly"]
rows = defaultdict(dict)
for l in open(D / (sys.argv[1] if len(sys.argv) > 1 else "res.jsonl")):
    r = json.loads(l)
    rows[r["problem"]][r["tag"]] = r
probs = sorted(p for p, d in rows.items() if all(t in d for t in TAGS)
               and all(d[t]["result"].get("status") not in ("read_error", "crash") for t in TAGS))
TL = 60.0


def gap(a, b):
    if a is None or b is None or math.isinf(a) or math.isinf(b):
        return 1.0
    return min(1.0, abs(a - b) / max(abs(a), abs(b), 1.0))


def solved(r):
    return r["result"].get("status") in ("optimal", "infeasible")


def tend(r):
    return min(TL, r["result"]["time"]) if solved(r) else TL


def integral(events, ref, te):
    """events: [(t, 値)] (時刻順)。ref との隔たりを 0..te で積む"""
    s, cur, t0 = 0.0, None, 0.0
    for t, v in events:
        t = min(t, te)
        s += gap(cur, ref) * (t - t0)
        cur, t0 = v, t
    s += gap(cur, ref) * (te - t0)
    return s


def best_ref(d):
    objs = [d[t]["result"].get("objective") for t in TAGS if d[t]["result"].get("objective") is not None]
    bnds = [d[t]["result"].get("bound") for t in TAGS if d[t]["result"].get("bound") is not None]
    bnds += [b[1] for t in TAGS for b in d[t]["bnd"]]
    po = min(objs) if objs else None
    opt = [d[t]["result"]["objective"] for t in TAGS if d[t]["result"].get("status") == "optimal"]
    pb = opt[0] if opt else (max(bnds) if bnds else None)
    return po, pb


def inc_events(r):
    ev, cur = [], math.inf
    for t, v, n in r["inc"]:
        if v < cur - 1e-9:
            ev.append((t, v, n)); cur = v
    return ev


def bnd_events(r):
    ev, cur = [], -math.inf
    for t, v, n in r["bnd"]:
        if v > cur + 1e-9:
            ev.append((t, v, n)); cur = v
    return ev


def sgm(xs, sh):
    return math.exp(sum(math.log(x + sh) for x in xs) / len(xs)) - sh


def boot_ratio(a, b, sh, n=2000, seed=1):
    """sgm(a)/sgm(b) - 1 の 95% 区間 (問題を引き直す)"""
    import random
    rnd = random.Random(seed)
    k = len(a)
    out = []
    for _ in range(n):
        ix = [rnd.randrange(k) for _ in range(k)]
        out.append(sgm([a[i] for i in ix], sh) / sgm([b[i] for i in ix], sh) - 1)
    out.sort()
    return out[int(0.025 * n)], out[int(0.975 * n)]


print(f"問題数 {len(probs)} (3 形とも揃ったもの)")
print()
# ---- 形どうしの比べ ----
per = {t: defaultdict(list) for t in TAGS}
for p in probs:
    d = rows[p]
    po, pb = best_ref(d)
    for t in TAGS:
        r = d[t]
        ie = [(a, b) for a, b, _ in inc_events(r)]
        be = [(a, b) for a, b, _ in bnd_events(r)]
        te = tend(r)
        pi = integral(ie, po, te)
        di = integral(be, pb, te)
        obj, bd = r["result"].get("objective"), r["result"].get("bound")
        per[t]["pi"].append(pi)
        per[t]["di"].append(di)
        per[t]["time"].append(tend(r) if solved(r) else TL)
        per[t]["solved"].append(solved(r))
        per[t]["gap"].append(gap(obj, bd) if not solved(r) else 0.0)
        per[t]["pgap"].append(gap(obj, po))
        per[t]["dgap"].append(gap(bd, pb))
print("## 形どうし (時間・積分は shifted geomean、時間の shift 10 秒・積分の shift 1)")
print(f"{'形':10s} {'解けた':>6s} {'時間':>7s} {'主積分':>7s} {'双対積分':>8s} {'終の隔たり平均':>14s} {'最良解に届いた':>14s} {'最良下界に届いた':>16s}")
for t in TAGS:
    x = per[t]
    print(f"{t:10s} {sum(x['solved']):6d} {sgm(x['time'], 10):7.2f} {sgm(x['pi'], 1):7.2f} {sgm(x['di'], 1):8.2f} "
          f"{sum(x['gap']) / len(probs):14.4f} {sum(g < 1e-9 for g in x['pgap']):14d} {sum(g < 1e-9 for g in x['dgap']):16d}")
print()
for a, b in [("nocore", "def"), ("coreonly", "def")]:
    for k, sh in [("time", 10), ("pi", 1), ("di", 1)]:
        r = sgm(per[a][k], sh) / sgm(per[b][k], sh) - 1
        lo, hi = boot_ratio(per[a][k], per[b][k], sh)
        print(f"{a}/{b} {k:5s} {r * 100:+6.1f}% [{lo * 100:+.1f}, {hi * 100:+.1f}]")
print()
# 解けた問題の出入り
for a in ["nocore", "coreonly"]:
    only_a = [p for i, p in enumerate(probs) if per[a]["solved"][i] and not per["def"]["solved"][i]]
    only_d = [p for i, p in enumerate(probs) if per["def"]["solved"][i] and not per[a]["solved"][i]]
    print(f"{a} だけ解けた: {only_a}")
    print(f"def だけ解けた ({a} と比べ): {only_d}")
print()

# ---- 解の寄与 (def・coreonly) ----
for t in ["def", "coreonly", "nocore"]:
    cnt, last, red = defaultdict(int), defaultdict(int), defaultdict(float)
    for p in probs:
        r = rows[p][t]
        po, _ = best_ref(rows[p])
        ev = inc_events(r)
        te = tend(r)
        prev = None
        for i, (tt, v, n) in enumerate(ev):
            cnt[n] += 1
            t1 = ev[i + 1][0] if i + 1 < len(ev) else te
            # この解が効いている間 (tt..te) の隔たりの減り。後の解が出ても、この解の分の減りは te まで続くとして数える
            red[n] += (gap(prev, po) - gap(v, po)) * max(0.0, te - min(tt, te))
            prev = v
        if ev and r["result"].get("objective") is not None:
            last[ev[-1][2]] += 1
    tot = sum(red.values()) or 1.0
    print(f"## 解の寄与 ({t}): 部品, 改善の回数, 最良の解を出した問題数, 主積分の減りの割合")
    for n in sorted(red, key=lambda n: -red[n])[:15]:
        print(f"  {n:28s} {cnt[n]:5d} {last[n]:4d} {red[n] / tot * 100:6.1f}%")
    print()

# ---- 下界の寄与 ----
for t in ["def", "coreonly", "nocore"]:
    cnt, last, up = defaultdict(int), defaultdict(int), defaultdict(float)
    for p in probs:
        r = rows[p][t]
        _, pb = best_ref(rows[p])
        ev = bnd_events(r)
        te = tend(r)
        prev = None
        for tt, v, n in ev:
            cnt[n] += 1
            up[n] += (gap(prev, pb) - gap(v, pb)) * max(0.0, te - min(tt, te))
            prev = v
        if ev:
            last[ev[-1][2]] += 1
    tot = sum(up.values()) or 1.0
    print(f"## 下界の寄与 ({t}): 部品, 上げた回数, 最後の下界を出した問題数, 双対積分の減りの割合")
    for n in sorted(up, key=lambda n: -up[n])[:15]:
        print(f"  {n:28s} {cnt[n]:5d} {last[n]:4d} {up[n] / tot * 100:6.1f}%")
    print()

# ---- core が効いた問題 (def で bool_core が最後の下界、または nocore より下界・時間が明らかに良い) ----
print("## 問題ごと: def で core (bool_core) の下界・core の解が効いたもの")
print(f"{'問題':28s} {'def 時間':>8s} {'nocore':>8s} {'coreonly':>8s} {'def 双対隔':>10s} {'nocore 双対隔':>12s} {'最後の下界':>14s} {'core の解':>8s}")
for i, p in enumerate(probs):
    d = rows[p]
    be = bnd_events(d["def"])
    lastb = be[-1][2] if be else "-"
    ncore = sum(1 for _, _, n in inc_events(d["def"]) if n == "core")
    bc = sum(1 for _, _, n in be if n == "bool_core")
    if bc == 0 and ncore == 0 and lastb != "bool_core":
        continue
    print(f"{p:28s} {per['def']['time'][i]:8.1f} {per['nocore']['time'][i]:8.1f} {per['coreonly']['time'][i]:8.1f} "
          f"{per['def']['dgap'][i]:10.4f} {per['nocore']['dgap'][i]:12.4f} {lastb:>14s} {ncore:8d}")
