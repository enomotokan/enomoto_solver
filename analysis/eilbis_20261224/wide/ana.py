"""clqcount の集計: python3 ana.py [種 ...] (既定は全部)。
- 伸び = 外側の最初の根の、最初のカットの輪の終わりの値 - 根の LP (最小化の向き。最大化の問題も内部で最小化なのでそのまま)。
- off2 が 10% 以上強い = 伸び off2 > 1.1 × 伸び def かつ 差 > 1e-6 × max(1, |根の LP|)。逆も同じ。どちらかの伸びがない (根で閉じた・時間切れ) 問題は「比べられない」。
- 閉じ方 = (根の終わりの下界 - 根の LP) / (最適値 - 根の LP)、最適値は miplib2017-v38.solu (=opt=・=best=)。
- 机上の得 = 試しで閉じ方の大きい方を選べたときの閉じ方 - 既定の閉じ方 (問題ごと、ポイント)。"""
import json, sys, math, random, collections
from pathlib import Path
D = Path(__file__).resolve().parent; A = D.parents[1]
solu = {}
for l in open(A / "coll2017_20261219/raw/miplib2017-v38.solu"):
    w = l.split()
    if len(w) > 2 and w[0] in ("=opt=", "=best="): solu[w[1]] = float(w[2])
seeds = [int(s) for s in sys.argv[1:]] or sorted(int(p.stem[5:]) for p in D.glob("res_s*.jsonl"))
R = collections.defaultdict(dict)
for s in seeds:
    for l in open(D / f"res_s{s}.jsonl"):
        r = json.loads(l); R[r["problem"]][s] = r
def gain(a):
    if not a or not a.get("loop0") or a.get("root_lp_value") is None: return None
    return float(a["loop0"][0][3]) - a["root_lp_value"]
def close(a, p):
    o = solu.get(p)
    if not a or o is None or a.get("root_lp_value") is None or a.get("root_bound") is None: return None
    den = o - a["root_lp_value"]
    if abs(den) <= 1e-9 * max(1, abs(o)): return None
    return max(-0.5, min(1.5, (a["root_bound"] - a["root_lp_value"]) / den))
def cls(r):
    d, o = r.get("def"), r.get("off2")
    if r.get("off2_skipped"): return "触れない"
    gd, go = gain(d), gain(o)
    if gd is None or go is None: return "比べられない"
    lp = d["root_lp_value"]; tol = 1e-6 * max(1, abs(lp))
    if abs(go - gd) <= tol: return "同じ"
    if go > 1.1 * gd + tol and go > gd: return "off2 強"
    if gd > 1.1 * go + tol and gd > go: return "既定 強"
    return "10% 未満"
s0 = seeds[0]
C = collections.Counter(); lists = collections.defaultdict(list)
for p, rr in sorted(R.items()):
    if s0 not in rr or "error" in rr[s0]: C["誤り"] += 1; continue
    c = cls(rr[s0]); C[c] += 1; lists[c].append(p)
print(f"種 {s0}: 問題 {sum(C.values())}", dict(C))
for c in ("off2 強", "既定 強"):
    print(f"\n{c} ({len(lists[c])} 問):")
    for p in lists[c]:
        r = rr = R[p]; row = []
        for s in seeds:
            if s in R[p] and "error" not in R[p][s]:
                x = R[p][s]; row.append(f"s{s} {cls(x)} 伸び {gain(x.get('def')):.4g}/{gain(x.get('off2')):.4g} 閉じ {close(x.get('def'), p)}/{close(x.get('off2'), p)}" if gain(x.get('def')) is not None and gain(x.get('off2')) is not None else f"s{s} {cls(x)}")
        print(" ", p, R[p][s0]["sets"], " | ".join(row))
# 向きのそろい (10% 以上動いた問題で、種がそろっているもの)
if len(seeds) > 1:
    agree = tot = 0
    for c in ("off2 強", "既定 強"):
        for p in lists[c]:
            ss = [s for s in seeds if s in R[p] and "error" not in R[p][s]]
            if len(ss) < len(seeds): continue
            tot += 1; agree += all(cls(R[p][s]) == c for s in ss)
    print(f"\n10% 以上動いた問題で、種 {seeds} の向きがすべてそろう: {agree} / {tot}")
# 机上の得 (閉じ方、ポイント): 各種で max(def, off2) - def。揺れ = 既定どうしの種の差
gains = []; noise = []
for p, rr in R.items():
    gs = []
    for s in seeds:
        x = rr.get(s)
        if not x or "error" in x: continue
        cd = close(x.get("def"), p); co = close(x.get("off2"), p) if x.get("off2") else cd
        if cd is None or co is None: continue
        gs.append(100 * (max(cd, co) - cd))
    if gs: gains.append(sum(gs) / len(gs))
    cds = [close(rr[s].get("def"), p) for s in seeds if s in rr and "error" not in rr[s]]
    cds = [c for c in cds if c is not None]
    if len(cds) > 1: noise.append(100 * (max(cds) - min(cds)))
def boot(v, n=2000):
    random.seed(1); m = [sum(random.choices(v, k=len(v))) / len(v) for _ in range(n)]; m.sort(); return m[int(0.025 * n)], m[int(0.975 * n)]
if gains:
    print(f"\n机上の得 (選べたら、閉じ方のポイント、全 {len(gains)} 問の平均): {sum(gains)/len(gains):.3f} {boot(gains)}; 0 でない問題 {sum(g > 0.01 for g in gains)}")
if noise:
    print(f"既定の種どうしの閉じ方の差 (揺れ、{len(noise)} 問の平均): {sum(noise)/len(noise):.3f}")
# 試しの手間: 3 つ目の腕 = 今の試しの片側分 (probe_work / 2、根の LP の反復を 1 とした回数) を足す
pw = [R[p][s0]["def"]["probe_work"] for p in R if s0 in R[p] and "def" in R[p][s0] and R[p][s0]["def"].get("probe_work")]
if pw:
    pw.sort(); print(f"\n今の試しの手間 (根の LP 何回分、{len(pw)} 問): 中央 {pw[len(pw)//2]:.2f}、90% 点 {pw[int(0.9*len(pw))]:.2f}、予算 5。3 つ目の腕はその約半分を足す")
# 試しが見る値 (最初のカットの輪の伸び) で選んだときの得: off2 が 10% 以上強い種だけ off2 に替え、閉じ方の差を取る (ほかは 0)。種ごとに平均
real = []; per = []
for p, rr in R.items():
    gs = []
    for s in seeds:
        x = rr.get(s)
        if not x or "error" in x: continue
        cd = close(x.get("def"), p)
        if cd is None: continue
        if cls(x) == "off2 強":
            co = close(x.get("off2"), p)
            if co is None: continue
            gs.append(100 * (co - cd))
        else: gs.append(0.0)
    if gs:
        real.append(sum(gs) / len(gs))
        if any(abs(g) > 1e-9 for g in gs): per.append((p, [round(g, 2) for g in gs]))
if real:
    print(f"\n試しの値 (最初の輪の伸び) で選んだときの得 (閉じ方のポイント、{len(real)} 問の平均): {sum(real)/len(real):.3f} {boot(real)}")
    for p, g in sorted(per, key=lambda t: -sum(t[1])): print("  ", p, g)
