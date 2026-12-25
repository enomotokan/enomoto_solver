"""rmb5t の集計 (analysis/vsold_20261225/summ.py の写し): python3 summ.py 結果.jsonl ... 。A = def (既定)、B = not (RMB5 から `t` を抜く)。
比は not / def の (秒+10) の相乗平均 (1 未満なら抜いたほうが速い)。問題ごとに種をならしてから、問題で引き直す bootstrap の 95% 区間。
時間切れは制限の秒。「同じ道筋 = 1」は 1T で状態・ノード数・目的値が同じ組の比を 1 にしたもの。neos5 抜きも出す。"""
import json, math, random, sys
from collections import defaultdict
R = {}
for f in sys.argv[1:]:
    for l in open(f):
        r = json.loads(l); R[(r["threads"], {"def": "A", "not": "B"}[r["tag"].split("_")[0]], r["problem"], r["seed"])] = r
ok = lambda r: r["result"].get("status") in ("optimal", "infeasible")
sec = lambda r: min(r["result"].get("time") or r["tl"], r["tl"]) if ok(r) else r["tl"]
same = lambda a, b: a["threads"] == 1 and all(a["result"].get(k) == b["result"].get(k) for k in ("status", "nodes", "objective"))
def ci(v):
    g = random.Random(1); b = sorted(sum(g.choices(v, k=len(v))) / len(v) for _ in range(4000))
    return f"{math.exp(sum(v)/len(v)):.3f} [{math.exp(b[100]):.3f}, {math.exp(b[3899]):.3f}] ({len(v)} 問)"
for th in sorted({k[0] for k in R}):
    ks = sorted({(p, s) for (t, a, p, s) in R if t == th and (th, "A", p, s) in R and (th, "B", p, s) in R})
    seeds = sorted({s for _, s in ks})
    raw, sp, bad, sa, sb, nsame = defaultdict(list), defaultdict(list), [], defaultdict(int), defaultdict(int), 0
    rss = []
    for p, s in ks:
        a, b = R[(th, "A", p, s)], R[(th, "B", p, s)]
        x = math.log((sec(b) + 10) / (sec(a) + 10)); raw[p].append(x)
        sm = same(a, b); nsame += sm; sp[p].append(0.0 if sm else x)
        sa[s] += ok(a); sb[s] += ok(b)
        for t, r in (("A", a), ("B", b)):
            if r["result"].get("status") not in ("optimal", "infeasible", "time_limit"): bad.append(f"{p} s{s} {t} {r['result'].get('status')}")
        if ok(a) and ok(b) and a["result"].get("objective") is not None and b["result"].get("objective") is not None and abs(a["result"]["objective"] - b["result"]["objective"]) > 1e-6 * max(1, abs(a["result"]["objective"])):
            bad.append(f"{p} s{s} 目的値 {a['result']['objective']} / {b['result']['objective']}")
        ra, rb = a.get("max_rss_mb") or 0, b.get("max_rss_mb") or 0
        if abs(rb - ra) > max(50, 0.2 * ra): rss.append(f"{p} s{s} {ra}→{rb}")
    print(f"== {th}T 種 {seeds}: {len(ks)} 組、同じ道筋 {nsame}")
    for name, d in (("そのまま", raw), ("同じ道筋 = 1", sp)):
        v = [sum(z) / len(z) for z in d.values()]
        v3 = [sum(z) / len(z) for p, z in d.items() if p not in ("mc11", "timtab1", "noswot")]
        v5 = [sum(z) / len(z) for p, z in d.items() if p != "neos5"]
        print(f"  {name:8s} 全部 {ci(v)}  mc11・timtab1・noswot 抜き {ci(v3)}  neos5 抜き {ci(v5)}")
    print("  解けた数 (A → B): " + "、".join(f"種 {s} {sa[s]} → {sb[s]}" for s in seeds))
    print("  落ち・食い違い:", bad or "なし")
    o = sorted((sum(z) / len(z), p) for p, z in raw.items())
    fmt = lambda q: f"{q[1]} {math.exp(q[0]):.2f} (" + "; ".join(f"{sec(R[(th,'A',q[1],s)]):.0f}{'' if ok(R[(th,'A',q[1],s)]) else '*'}→{sec(R[(th,'B',q[1],s)]):.0f}{'' if ok(R[(th,'B',q[1],s)]) else '*'}" for s in seeds if (th, 'A', q[1], s) in R and (th, 'B', q[1], s) in R) + ")"
    print("  大きく動いた (1.5 倍超・1/1.5 未満、* は時間切れ):")
    print("    速い:", "、".join(fmt(q) for q in o if q[0] < -math.log(1.5)) or "なし")
    print("    遅い:", "、".join(fmt(q) for q in o[::-1] if q[0] > math.log(1.5)) or "なし")
    print("  最大 RSS が 20% かつ 50 MB を超えて動いた (A → B, MB):", "、".join(rss) or "なし")
