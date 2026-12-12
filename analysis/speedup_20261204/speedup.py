"""1T → 4T の伸びを問題ごとに見る (新しく回さない、既存の結果だけ):
python analysis/speedup_20261204/speedup.py {rel240b|rel240} → 標準出力。
- 伸び = (1T の秒 + 10) / (4T の秒 + 10)。解けない回 (時間切れ・crash など) は 600 秒で数える。
- 全体の伸び = ずらし幾何平均の比 (ずらし 10 秒)。
- 伸びの悪い問題 (伸び < 1.2、両方時間切れを除く) を、ノード数と秒から次の 2 つの因子に分ける:
    伸び ≒ (N1 / N4) × (4T のノードの速さ / 1T のノードの速さ)
    ノードの効率 = N1 / N4 (4T でノードが増えると 1 未満)
    速さの伸び = (N4 / T4) / (N1 / T1) (4 本で回れば理想は 4。根の逐次部分・取り合い・待ちで下がる)
  分類:
    根 (木が短い): N1 ≤ 30 かつ N4 ≤ 30 (根でほぼ決まる。並列にできるのは木だけ)
    ノード増: ノードの効率 < 0.67 で、速さの伸び ≥ 2
    速さが出ない: 速さの伸び < 2 (根の長さ・取り合い・待ちの区別は行からはつかない)
    両方: ノードの効率 < 0.67 かつ速さの伸び < 2
    そのほか: 上のどれでもない
  片方が時間切れの問題は、時間切れ側のノード数がその時点の数なので、速さの伸びだけ見る。
"""
import collections, glob, json, math, sys
from pathlib import Path
A = Path(__file__).resolve().parent.parent
TL, SH = 600.0, 10.0
which = sys.argv[1] if len(sys.argv) > 1 else "rel240b"
D = A / ("rel240b_20261203" if which == "rel240b" else "rel240_20261202")
c1, c4 = "def_t1", "def_t4"
R = {}
for g in sorted(glob.glob(str(D / "res_s*.jsonl")) + glob.glob(str(D / "res_retake_*.jsonl"))):
    for l in open(g, encoding="utf-8"):
        if not l.strip(): continue
        r = json.loads(l)
        if r["cfg"] not in (c1, c4): continue
        k = (r["problem"], r["cfg"])
        if k in R and R[k].get("retake") and not r.get("retake"): continue
        st = str(r["result"].get("status") or "").lower()
        if k not in R or r.get("retake") or st not in ("crash", "fetch_error"):
            R[k] = r
PJ = json.loads((D / "problems.json").read_text())
def st(r): return str(r["result"].get("status") or "").lower()
def solved(r): return st(r) in ("optimal", "infeasible")
def t(r): return min(r["result"].get("time") or TL, TL) if solved(r) else TL
rows = []
for p in PJ["all"]:
    a, b = R.get((p, c1)), R.get((p, c4))
    if not a or not b: continue
    T1, T4 = t(a), t(b); s1, s4 = solved(a), solved(b)
    N1, N4 = a["result"].get("nodes") or 0, b["result"].get("nodes") or 0
    # 時間切れ側の秒は実際に回った秒 (ノードの速さ用)
    w1 = min(a["result"].get("time") or TL, TL); w4 = min(b["result"].get("time") or TL, TL)
    sp = (T1 + SH) / (T4 + SH)
    eff = (N1 / N4) if (s1 and s4 and N4 > 0 and N1 > 0) else None
    thr = ((N4 / w4) / (N1 / w1)) if (N1 > 0 and N4 > 0 and w1 > 0 and w4 > 0) else None
    rows.append(dict(p=p, T1=T1, T4=T4, s1=s1, s4=s4, N1=N1, N4=N4, sp=sp, eff=eff, thr=thr,
                     lp1=a["result"].get("root_lp_time"), lp4=b["result"].get("root_lp_time"),
                     st1=st(a), st4=st(b), M=p in PJ["M"]))
both_to = [r for r in rows if not r["s1"] and not r["s4"]]
live = [r for r in rows if r["s1"] or r["s4"]]
def gm(xs): return math.exp(sum(math.log(x) for x in xs) / len(xs))
print(f"[{which}] 対のそろった問題 {len(rows)}、両方時間切れ {len(both_to)}、少なくとも片方が解けた {len(live)}")
print(f"全体の伸び (ずらし幾何平均の比): 240 問 {gm([r['sp'] for r in rows]):.3f}、片方以上解けた {gm([r['sp'] for r in live]):.3f}、"
      f"そのうち 1T ≥ 10 秒 {gm([r['sp'] for r in live if r['T1'] >= 10]):.3f}、1T ≥ 60 秒 {gm([r['sp'] for r in live if r['T1'] >= 60]):.3f}")
print(f"解けた数 1T {sum(r['s1'] for r in rows)} → 4T {sum(r['s4'] for r in rows)}")
def hist(rs, name):
    b = collections.Counter()
    for r in rs:
        x = r["sp"]; b["<1" if x < 1 else "1-1.2" if x < 1.2 else "1.2-2" if x < 2 else "2-3" if x < 3 else ">=3"] += 1
    print(f"  {name} ({len(rs)} 問): " + "、".join(f"{k} {b[k]}" for k in ["<1", "1-1.2", "1.2-2", "2-3", ">=3"]))
print("伸びの分布 (両方時間切れを除く):")
hist(live, "片方以上解けた")
hist([r for r in live if max(r["T1"], r["T4"]) >= 10], "どちらかが 10 秒以上")
hist([r for r in live if r["T1"] >= 60], "1T ≥ 60 秒")
# 因子の分布 (両方解けて 1T ≥ 10 秒)
bs = [r for r in live if r["s1"] and r["s4"] and r["T1"] >= 10 and r["eff"] and r["thr"]]
if bs:
    print(f"両方解けて 1T ≥ 10 秒の {len(bs)} 問: ノードの効率 N1/N4 の幾何平均 {gm([r['eff'] for r in bs]):.3f}、"
          f"速さの伸びの幾何平均 {gm([r['thr'] for r in bs]):.3f}、伸び {gm([(r['T1']) / (r['T4']) for r in bs]):.3f} (ずらしなし)")
def cls(r):
    if r["N1"] <= 30 and r["N4"] <= 30: return "根"
    if r["eff"] is None:
        return "速さが出ない" if (r["thr"] is not None and r["thr"] < 2) else "そのほか"
    lowe, lowt = r["eff"] < 0.67, (r["thr"] is not None and r["thr"] < 2)
    return "両方" if lowe and lowt else "ノード増" if lowe else "速さが出ない" if lowt else "そのほか"
bad = sorted([r for r in live if r["sp"] < 1.2 and max(r["T1"], r["T4"]) >= 10], key=lambda r: r["sp"])
easy_bad = [r for r in live if r["sp"] < 1.2 and max(r["T1"], r["T4"]) < 10]
print(f"伸びの悪い問題 (伸び < 1.2、どちらかが 10 秒以上): {len(bad)} 問 (両方 10 秒未満で伸び < 1.2 は別に {len(easy_bad)} 問)")
cc = collections.Counter(cls(r) for r in bad)
print("  分類: " + "、".join(f"{k} {v}" for k, v in cc.most_common()))
f = lambda x: "-" if x is None else f"{x:.2f}"
print("| 問題 | 1T 秒 | 4T 秒 | 伸び | N1 | N4 | N1/N4 | 速さの伸び | 根 LP 秒 1T/4T | 分類 |")
print("|---|---|---|---|---|---|---|---|---|---|")
for r in bad:
    s = lambda sec, ok, stt: f"{sec:.1f}" if ok else f"({stt[:2]})"
    print(f"| {r['p']} | {s(r['T1'], r['s1'], r['st1'])} | {s(r['T4'], r['s4'], r['st4'])} | {r['sp']:.2f} | {r['N1']} | {r['N4']} | {f(r['eff'])} | {f(r['thr'])} | {f(r['lp1'])}/{f(r['lp4'])} | {cls(r)} |")
json.dump(rows, open(Path(__file__).resolve().parent / f"rows_{which}.json", "w"), ensure_ascii=False, indent=0)
