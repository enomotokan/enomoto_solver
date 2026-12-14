# 600 秒の比べ (cmp_cutcap600.py の結果) をまとめる: summ600.py <jsonl>
# 解けた数、時間のずらし幾何平均 (ずらし 10 秒、時間切れは 600 秒)、最後の gap、primal integral (incs から、最良値を基準)。
import json, sys, math
R = {}
for l in open(sys.argv[1]):
    r = json.loads(l); R.setdefault(r["problem"], {})[r["cfg"]] = r["result"]
TL = 600.0
def gap(o, b):
    if o is None or b is None: return 1.0
    if abs(o - b) < 1e-9: return 0.0
    return min(1.0, abs(o - b) / max(abs(o), abs(b), 1e-9))
def pint(res, best):
    inc = res.get("incs") or []; t0, g0, s = 0.0, 1.0, 0.0
    end = min(res["time"], TL)
    for t, v in inc:
        t = min(t, end); s += g0 * (t - t0); t0 = t
        g0 = 0.0 if abs(v - best) < 1e-9 else min(1.0, abs(v - best) / max(abs(v), abs(best), 1e-9))
    s += g0 * (TL - t0) if res["status"] != "optimal" else g0 * (end - t0)
    return s
cfgs = ["def", "cutcap", "flatg"]
done = [p for p in R if all(c in R[p] for c in cfgs)]
print(f"完了した問題 {len(done)} / {len(R)}")
print(f"{'問題':28s} " + " ".join(f"{c:>22s}" for c in cfgs))
agg = {c: [0, 0.0, 0.0] for c in cfgs}
for p in done:
    best = None
    for c in cfgs:
        for t, v in R[p][c].get("incs") or []:
            best = v if best is None or v < best else best  # 最小化
    row = []
    for c in cfgs:
        r = R[p][c]; t = min(r["time"], TL) if r["status"] == "optimal" else TL
        pi = pint(r, best) if best is not None else TL
        g = gap(r.get("objective"), r.get("bound"))
        agg[c][0] += r["status"] == "optimal"; agg[c][1] += math.log(t + 10); agg[c][2] += math.log(pi + 10)
        row.append(f"{t:6.1f}s g{g:6.4f} pi{pi:6.1f}")
    print(f"{p:28s} " + " ".join(row))
n = len(done)
for c in cfgs:
    print(f"{c:7s} 解けた {agg[c][0]:2d}  時間 sgm {math.exp(agg[c][1]/n)-10:7.1f} (def 比 {math.exp((agg[c][1]-agg['def'][1])/n):.3f})  pi sgm {math.exp(agg[c][2]/n)-10:6.1f} (def 比 {math.exp((agg[c][2]-agg['def'][2])/n):.3f})")
