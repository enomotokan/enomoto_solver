"""res_p.jsonl をまとめる: python pcmp_sum.py。スレッドごと・設定ごとに、解けた数、全設定で解けた問題の時間のずらし幾何平均 (ずらし 1 秒)、
base と比べた主双対差 (gap) の良し悪し (差 1e-4 超)、上限の超過 (time − 60) の最大を出す。"""
import json, math, sys
from pathlib import Path
D = Path(__file__).resolve().parent
rows = [json.loads(l) for l in (D / "res_p.jsonl").read_text().splitlines() if l.strip()]
R = {(r["problem"], r["cfg"], r["threads"]): r["result"] for r in rows}
cfgs = ["base", "new", "tf"]
def gap(x):
    o, b = x.get("objective"), x.get("bound")
    if x.get("status") == "optimal": return 0.0
    if o is None or b is None: return 1.0
    d = max(abs(o), abs(b), 1e-9)
    return min(1.0, abs(o - b) / d)
for th in (1, 4):
    probs = sorted({p for (p, c, t) in R if t == th and all((p, k, th) in R for k in cfgs)})
    print(f"== {th}T  {len(probs)} 問")
    allsolved = [p for p in probs if all(R[(p, k, th)].get("status") in ("optimal", "infeasible") for k in cfgs)]
    for c in cfgs:
        s = [R[(p, c, th)] for p in probs]
        ns = sum(x.get("status") in ("optimal", "infeasible") for x in s)
        sg = math.exp(sum(math.log(R[(p, c, th)]["time"] + 1) for p in allsolved) / max(1, len(allsolved))) - 1
        crash = sum(x.get("status") in ("crash", "killed") for x in s)
        ov = max((x.get("time", 0) - 60, p) for x, p in zip(s, probs))
        line = f"  {c:4s} 解けた {ns}  時間 sgm({len(allsolved)} 問) {sg:.2f}  crash {crash}  超過最大 {ov[0]:+.2f} ({ov[1]})"
        if c != "base":
            b = w = 0; bl = []; wl = []
            for p in probs:
                g0, g1 = gap(R[(p, "base", th)]), gap(R[(p, c, th)])
                if g1 < g0 - 1e-4: b += 1; bl.append(p)
                elif g1 > g0 + 1e-4: w += 1; wl.append(p)
            line += f"  gap 良 {b} / 悪 {w}"
        print(line)
    for c in ("new", "tf"):
        for p in probs:
            a, x = R[(p, "base", th)], R[(p, c, th)]
            sa, sx = a.get("status") in ("optimal", "infeasible"), x.get("status") in ("optimal", "infeasible")
            if sa != sx:
                print(f"    {c} 解け方の違い {p}: base {a.get('status')} {a.get('time'):.1f} → {x.get('status')} {x.get('time'):.1f}")
