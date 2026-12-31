"""LP の値が「列の上下限だけの自明な下界 Σ min(c lo, c up)」のままの問題を 240 問で数える: python3 triv.py → triv.txt。
LP の値は publog.json (HiGHS の公開ログ、HiGHS の前処理の後の根の LP)。無ければ COPT の値。当方の成績は ../../rel240g_20261228 (4T、2 並び)。"""
import json, math, sys
from concurrent.futures import ProcessPoolExecutor as PE
from pathlib import Path
D = Path(__file__).resolve().parent; W = D.parents[2]
def triv(p):
    import highspy
    f = W / ".miplib_cache" / f"{p}.mps"
    if not f.exists(): return p, None
    if f.stat().st_size > 150e6: return p, None
    h = highspy.Highs(); h.setOptionValue("output_flag", False); h.readModel(str(f)); lp = h.getLp(); s = -1 if lp.sense_ == highspy.ObjSense.kMaximize else 1; t = 0.0
    for c, l, u in zip(lp.col_cost_, lp.col_lower_, lp.col_upper_):
        if c: t += min(s * c * l, s * c * u)
    return p, s * t + lp.offset_
if __name__ == "__main__":
    L = json.load(open(D / "publog.json")); C = D / "triv.json"; T = json.load(open(C)) if C.exists() else {}
    with PE(3) as ex:
        for p, t in ex.map(triv, [p for p in L if T.get(p) is None]): T[p] = t if t is None or math.isfinite(t) else "inf"
    json.dump(T, open(C, "w"), indent=0)
    ok = {}
    for f in (D.parents[1] / "rel240g_20261228").glob("res_s*.jsonl"):
        for r in map(json.loads, open(f)):
            if r.get("solver") == "ours" and r["th"] == 4: ok.setdefault(r["problem"], []).append(r["status"] in ("optimal", "infeasible"))
    o = []
    for p, l in L.items():
        v = ((l.get("highs") or {}).get("lp") or {}).get("bound"); v = ((l.get("copt") or {}).get("lp") or {}).get("bound") if v is None else v; z = [((l.get(s) or {}).get("last") or {}) for s in ("copt", "highs", "optv")]
        opt = next((q["inc"] for q in z if q.get("inc") is not None and q.get("bound") is not None and abs(q["inc"] - q["bound"]) <= 2e-4 * max(1, abs(q["inc"]))), None); t = T.get(p)
        if v is None or t is None or opt is None: o.append((p, None)); continue
        g = abs(opt - v) / max(abs(opt), abs(v), 1e-9); o.append((p, g > .01, t != "inf" and g > .01 and abs(v - t) <= 1e-6 * max(1, abs(t)), g))
    k = [q for q in o if q[1] is not None]; print("値の取れた", len(k), "取れない", len(o) - len(k))
    st = lambda p: "両方解けた" if all(ok.get(p, [False])) else "どちらかで時間切れ"
    for s in ("両方解けた", "どちらかで時間切れ"):
        G = [q for q in k if st(q[0]) == s]; print(s, len(G), "うち隙間 > 1%:", sum(q[1] for q in G), "うち自明:", sum(q[2] for q in G), sorted(q[0] for q in G if q[2]))
