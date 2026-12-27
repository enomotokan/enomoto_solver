"""res_root.jsonl の集計 (README 3 節の決め)。最善の解の値は、同じ問題 (×1・q1・q2) の走と reorder_20261227 の走の最適値・最善の値から取る。"""
import glob, json, math, random, re
R = {(r["p"], r["arm"]): r for r in map(json.loads, open("res_root.jsonl"))}
base = lambda p: p.split("__")[0]
# 最善の値 (内部の向き = 最小化。sense を掛けて直す)
sense = {base(p): r["stop"]["sense"] for (p, a), r in R.items() if r.get("stop")}
best = {}; SH = json.load(open("shift.json"))  # ログの値と利用者向けの値の、走ごとの定数のずれ (shift.py)
def note(p, v):
    b = base(p)
    if v is not None and b in sense: v = v * sense[b]; best[b] = min(best.get(b, math.inf), v)
for (p, a), r in R.items(): note(p, r.get("obj"))
for f in glob.glob("../reorder_20261227/res_*.jsonl"):
    for l in open(f):
        try: r = json.loads(l)
        except ValueError: continue
        o = r.get("objective", r.get("obj")); note(r.get("problem", r.get("p", "?")), o if isinstance(o, (int, float)) and r.get("status") in ("optimal", "time_limit", "feasible") else None)
N = r"(-?[\d.]+(?:e[+-]?\d+)?)"
def parse(r):
    h, rd = None, {}
    for l in r["log"]:
        k = int(re.search(r"round (\d+)", l)[1]); d = rd.setdefault(k, {})
        if l.startswith("STALLHOLD"):
            if h is None: m = re.search(rf"reason (\w+) obj {N} tk {N}", l); h = (k, m[1], float(m[2]), float(m[3]))
        elif l.startswith("CUTFRAC"): m = re.search(rf"obj {N} nfrac (\d+) F {N}", l); d.update(obj=float(m[1]), nf=int(m[2]), F=float(m[3]))
        elif l.startswith("CUTMOVE"): m = re.search(rf"obj {N} dist {N} step {N}", l); d.update(obj=float(m[1]), dist=float(m[2]), step=float(m[3]))
        elif l.startswith("CUTSEL"): m = re.search(r"chosen (\d+) seen (\d+)", l); d.update(ch=int(m[1]), old=int(m[2]))
    return h, rd
mean = lambda v: sum(v) / len(v) if v else float("nan")
T, reasons, mism = [], {}, []
for (p, a), r in R.items():
    if a == "D":
        k = r["stop"]["reason"] if r.get("stop") else "none"; reasons.setdefault(k, []).append(p); continue
    if not r.get("stop"): print("K にループの記録がない:", p, r["status"], "D:", R[p, "D"].get("stop") and R[p, "D"]["stop"]["reason"], len(r["log"])) if R[p, "D"].get("stop") else None; continue
    h, rd = parse(r); s = r["stop"]; d = R[p, "D"]
    dl = d.get("stop") and d["stop"]["reason"] in ("stall", "intobj_stall")
    if bool(h) != bool(dl) or h and abs(d["stop"]["obj1"] - h[2]) > 1e-7 * max(1, abs(h[2])): mism.append((p, h, d.get("stop") and (d["stop"]["reason"], d["stop"]["rounds"], d["stop"]["obj1"])))
    if not h: continue
    b = best.get(base(p), math.inf) - s["sense"] * SH[p]["shift"]; gap = b - s["obj0"]; d_obj = s["obj1"] - h[2]
    if abs(d_obj) <= 1e-9 * max(1, abs(h[2])): d_obj = 0.0
    w = [rd[k] for k in range(max(0, h[0] - 4), h[0] + 1) if k in rd]; w0 = [rd[k] for k in range(max(0, h[0] - 9), h[0] - 4) if k in rd]
    nf = [x["nf"] for x in w if "nf" in x]
    f = dict(nf=nf[-1] / nf[0] if len(nf) > 1 and nf[0] else float("nan"), new=1 - sum(x.get("old", 0) for x in w) / max(1, sum(x.get("ch", 0) for x in w)), move=mean([x["step"] for x in w if "step" in x]) / max(1e-9, w[-1].get("dist", 0)) if any("step" in x for x in w) else float("nan"))
    T.append(dict(p=p, reason=h[1], at=h[0], end=s["rounds"], why=s["reason"], gain=d_obj, frac=d_obj / gap if gap > 1e-9 * max(1, abs(b)) and math.isfinite(gap) else (0.0 if d_obj == 0 else float("nan")), pre=(h[2] - s["obj0"]) / gap if gap > 1e-9 and math.isfinite(gap) else float("nan"), cost=(s["tk_loop"] - h[3]) / max(1, h[3]), tk=(s["tk_loop"] - h[3]) / 1e9, **f))
print("## D の止まり方 (最初の根のループ)\n"); [print(f"- {k}: {len(v)} 本 ({len({base(p) for p in v})} 問)") for k, v in sorted(reasons.items(), key=lambda t: -len(t[1]))]
print(f"\nD の止め所と K の印の食い違い: {len(mism)} 本"); [print("  ", *m) for m in mism]
up = [t for t in T if t["frac"] >= 0.01]; B = lambda x: {base(t["p"]) for t in x}
print(f"\n停滞で止まった {len(T)} 本 ({len(B(T))} 問)、伸びた {len(up)} 本 ({len(B(up))} 問)、隙間が分からず判定できない {sum(math.isnan(t['frac']) for t in T)} 本、上がりが 0 の {sum(t['gain'] == 0 for t in T)} 本")
for q in ("×1", "q1", "q2"):
    g = [t for t in T if (("__" not in t["p"]) if q == "×1" else t["p"].endswith("__" + q))]; print(f"  {q}: 停滞 {len(g)}、伸びた {sum(t['frac'] >= 0.01 for t in g)}")
for q in ("stall", "intobj_stall"): g = [t for t in T if t["reason"] == q]; print(f"  {q}: 停滞 {len(g)}、伸びた {sum(t['frac'] >= 0.01 for t in g)}")
print("\n| 問題 | 判定 | 止め所 | 終わり | 隙間の割合 (前) | 伸び (割合) | 手間 (倍) | 手間 (秒) | 小数の列 | 新しいカット | 解の動き |\n|---|---|---|---|---|---|---|---|---|---|---|")
for t in sorted(T, key=lambda t: -(t["frac"] if t["frac"] == t["frac"] else 9)): print(f"| {t['p']} | {t['reason']} | {t['at']} | {t['end']} {t['why']} | {t['pre']:.3f} | {t['frac']:.4f} | {t['cost']:.2f} | {t['tk']:.2f} | {t['nf']:.2f} | {t['new']:.2f} | {t['move']:.3f} |")
# AUC: 問題ごとの重みを 1 にし (本数で割る)、問題を選び直す
def auc(items, k):
    a = [(t[k], w) for t, w in items if t["frac"] >= 0.01 and t[k] == t[k]]; b = [(t[k], w) for t, w in items if t["frac"] < 0.01 and t[k] == t[k]]
    n = sum(w for _, w in a) * sum(w for _, w in b)
    return sum(wa * wb * ((x > y) + 0.5 * (x == y)) for x, wa in a for y, wb in b) / n if n else float("nan")
G = {}; [G.setdefault(base(t["p"]), []).append(t) for t in T]; rng = random.Random(1); names = sorted(G)
print("\n| 量 | AUC (大きいほど伸びる) [98.3%] |\n|---|---|")
for k in ("nf", "new", "move"):
    z = sorted(v for v in (auc([(t, 1 / len(G[b])) for b in rng.choices(names, k=len(names)) for t in G[b]], k) for _ in range(2000)) if v == v)
    print(f"| {k} | {auc([(t, 1 / len(G[b])) for b in names for t in G[b]], k):.3f} [{z[int(len(z) * .0083)]:.3f}, {z[int(len(z) * .9917)]:.3f}] |" if z else f"| {k} | - |")
