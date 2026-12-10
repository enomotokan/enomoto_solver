"""CWREFIT の集計: python analysis/cwrefit_20261210/summ.py <res の名前,...> [on の設定=def]
段 1: 1T・種 1・def の回の主の木のノード 500 (なければ終わり) の r = 作った衝突 / ノード (p2inf_20261119 5.1 と同じ数え) と、
      LCG の節を足した r_lcg = (作った衝突 + 木に入った LCG の節) / ノード、終わりの r・r̄ (移動平均)・σ。11-19 の版 (feat.jsonl) の r と並べる。
段 2: 問題ごとに on (既定は def、actc も) と off の時間の比 ((t + 1) の比、打ち切りは上限の秒) の対数を、1T・4T × 種の回で平均し、
      t 分布の 95% 区間が 0 より上なら「害」、下なら「得」とする (新しい決め打ちの値を置かないため、区間で決める)。
      中心 = 害の r の最大と得の r の最小の真ん中 (5.1 の規則)。幅 = 害の側の多く (最大を除いた次の値 h2) で σ ≤ 0.1、得の側の多く (最小を除いた
      次の値 b2) で σ ≥ 0.75 になる一番広い幅: min((中心 − h2) / ln 9, (b2 − 中心) / ln 3) (11-19 の 0.46・0.80 は、害 8 問・得 8 問のそれぞれ 2 番目)。"""
import json, math, sys
from collections import defaultdict
from pathlib import Path
D = Path(__file__).resolve().parent
WT = D.parents[1]
names = sys.argv[1].split(",")
rows = [json.loads(l) for n in names for l in open(D / f"res_{n}.jsonl") if l.strip()]
old = {}
for l in open(WT / "analysis/p2inf_20261119/feat.jsonl"):
    r = json.loads(l)
    if r.get("nodes") and int(r["nodes"]) > 0: old[r["problem"]] = int(r["conflicts"]) / int(r["nodes"])
def rr(f, lcg=False):
    if not f or not f.get("nodes"): return None
    return (f["conflicts"] + (f.get("lcg_in", 0) if lcg else 0)) / f["nodes"]
# 段 1
feat = {}
for r in rows:
    if r["th"] == "1" and r["seed"] == 1 and r["cfg"] == "def":
        f = r["feat500"] or r["feat_end"]
        feat[r["problem"]] = dict(r=rr(f), r_lcg=rr(f, True), kind="500" if r["feat500"] else "end", nodes=(f or {}).get("nodes"),
                                  r_end=rr(r["feat_end"]), r_end_lcg=rr(r["feat_end"], True),
                                  rbar_end=(r["feat_end"] or {}).get("rbar"), sig_end=(r["feat_end"] or {}).get("sig"), old=old.get(r["problem"]))
def fmt(x): return "–" if x is None else f"{x:.2f}"
print("## 段 1: 1T・種 1・def の r (作った衝突 / ノード)\n")
print("| 問題 | ノード 500 の r | + LCG の節 | 11-19 の r | 終わりの r | 終わり + LCG | 終わりの r̄ | 終わりの σ |")
print("|---|---|---|---|---|---|---|---|")
for p in sorted(feat, key=lambda p: (feat[p]["r"] is None, feat[p]["r"] or 0)):
    v = feat[p]
    print(f"| {p}{'' if v['kind'] == '500' else ' (終わり ' + str(v['nodes']) + ')'} | {fmt(v['r'])} | {fmt(v['r_lcg'])} | {fmt(v['old'])} | {fmt(v['r_end'])} | {fmt(v['r_end_lcg'])} | {fmt(v['rbar_end'] if v['rbar_end'] is not None and v['rbar_end'] >= 0 else None)} | {fmt(v['sig_end'])} |")
both = [(v["old"], v["r"]) for v in feat.values() if v["old"] is not None and v["r"] is not None]
if both:
    lr = [math.log((b + 0.01) / (a + 0.01)) for a, b in both]
    print(f"\n- 11-19 と今の両方にある {len(both)} 問: r の比 (今 / 11-19、+0.01) の幾何平均 {math.exp(sum(lr) / len(lr)):.2f}、"
          f"中央値 11-19 {sorted(a for a, _ in both)[len(both) // 2]:.2f} / 今 {sorted(b for _, b in both)[len(both) // 2]:.2f}")
for key, nm in (("r", "r"), ("r_lcg", "r + LCG")):
    xs = sorted(v[key] for v in feat.values() if v[key] is not None)
    if xs:
        q = lambda a: xs[min(len(xs) - 1, int(a * len(xs)))]
        print(f"- {nm} の分布 ({len(xs)} 問): 10% {q(0.1):.2f}・25% {q(0.25):.2f}・50% {q(0.5):.2f}・75% {q(0.75):.2f}・90% {q(0.9):.2f}、0.69 以上 {sum(x >= 0.69 for x in xs)} 問")
# 段 2
T95 = {1: 12.71, 2: 4.30, 3: 3.18, 4: 2.78, 5: 2.57, 6: 2.45, 7: 2.36, 8: 2.31, 9: 2.26, 10: 2.23, 11: 2.20}
t = defaultdict(dict)
for r in rows:
    tm = r["time"] if r["status"] == "optimal" and r["time"] is not None else r["tl"]
    t[(r["problem"], r["th"], r["seed"])][r["cfg"]] = (tm, r)
def judge(on, ths):
    out = {}
    for p in sorted({k[0] for k in t}):
        ls = [math.log((v[on][0] + 1) / (v["off"][0] + 1)) for k, v in t.items() if k[0] == p and k[1] in ths and on in v and "off" in v]
        if len(ls) < 2: continue
        m = sum(ls) / len(ls); sd = math.sqrt(sum((x - m) ** 2 for x in ls) / (len(ls) - 1)); h = T95.get(len(ls) - 1, 2.0) * sd / math.sqrt(len(ls))
        out[p] = (m, m - h, m + h, len(ls), "害" if m - h > 0 else "得" if m + h < 0 else "")
    return out
def fit(j, key):
    H = sorted(feat[p][key] for p, v in j.items() if v[4] == "害" and p in feat and feat[p][key] is not None)
    B = sorted(feat[p][key] for p, v in j.items() if v[4] == "得" and p in feat and feat[p][key] is not None)
    if not H or not B: return H, B, None, None
    mid = (H[-1] + B[0]) / 2
    h2 = H[-2] if len(H) > 1 else H[-1]; b2 = B[1] if len(B) > 1 else B[0]
    s = min((mid - h2) / math.log(9), (b2 - mid) / math.log(3))
    return H, B, mid, s
for on in ("def", "actc"):
    for ths, tn in ((("1", "4"), "1T・4T"), (("1",), "1T"), (("4",), "4T")):
        j = judge(on, ths)
        if not j: continue
        print(f"\n## 段 2: {on} / off ({tn}、{len(j)} 問)\n")
        for p, v in sorted(j.items(), key=lambda kv: kv[1][0]):
            if v[4]: print(f"- {v[4]} {p}: {math.exp(v[0]):.2f} [{math.exp(v[1]):.2f}, {math.exp(v[2]):.2f}] ({v[3]} 回)、r {fmt(feat.get(p, {}).get('r'))}・r + LCG {fmt(feat.get(p, {}).get('r_lcg'))}")
        lm = [v[0] for v in j.values()]
        print(f"- 全体の幾何平均 {math.exp(sum(lm) / len(lm)):.3f}、害 {sum(v[4] == '害' for v in j.values())} 問・得 {sum(v[4] == '得' for v in j.values())} 問")
        for key in ("r", "r_lcg"):
            H, B, mid, s = fit(j, key)
            print(f"- {key}: 害の r {[round(x, 2) for x in H]}、得の r {[round(x, 2) for x in B]} → " +
                  ("出せない (片側が空)" if mid is None else f"中心 {mid:.3f}・幅 {s:.3f}" + (" (害の最大 ≥ 得の最小で重なる。幅が負なら分けられない)" if H[-1] >= B[0] else "")))
