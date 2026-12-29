"""scan.jsonl の集計"""
import json, os
D = os.path.dirname(os.path.abspath(__file__)); L = {json.loads(l)["p"]: json.loads(l) for l in open(os.environ.get("PS_OUT", D + "/scan.jsonl"))}; O = {}
for l in open(D + "/../../../scripts/miplib2017-v31.solu"):
    q = l.split()
    if len(q) == 3 and q[0] in ("=opt=", "=best="): O[q[1]] = float(q[2])
R = list(L.values()); print("問", len(R), "済み", sum("done" in r for r in R), "C あり", sum(r.get("C", 0) > 0 for r in R), "B だけ", sum(r.get("C", 0) == 0 and r.get("B", 0) > 0 for r in R), "S だけ", sum(r.get("C", 0) + r.get("B", 0) == 0 and r.get("S", 0) > 0 for r in R), "C あり・LP が時間切れ", sum(r.get("C", 0) > 0 and r.get("lps") != "Optimal" for r in R))
for r in sorted(R, key=lambda r: r["p"]):
    o = O.get(r["p"]); z = r.get("lp"); s = [r["p"], f"C{r.get('C')} B{r.get('B')} S{r.get('S')}", f"lp {z}", f"最適 {o}"]; show = False
    if r.get("lps") != "Optimal": continue
    for k in ("C", "A"):
        b = r.get(k + "1") if r.get(k + "1s") == "Optimal" else z
        for q in ("1", "2", "4", "n"):
            v = r.get(k + q)
            if v is None: continue
            if r.get(k + q + "s") != "Optimal": s.append(f"{k}{q} {'大' if v == '大きい' else '時'}"); continue
            g = v - b if q != "1" else v - z; f = g / abs(abs(o) - abs(z)) * 100 if o is not None and abs(abs(o) - abs(z)) > 1e-9 else float("nan")
            s.append(f"{k}{q} {v:.6g} ({f:.1f}%、{r[k + q + 't']}s)"); show |= g > 1e-6 * (1 + abs(z))
    if show or os.environ.get("ALL"): print(" | ".join(s))
print("途中", [(r["p"], r.get("err", "")[-60:]) for r in R if "done" not in r])
