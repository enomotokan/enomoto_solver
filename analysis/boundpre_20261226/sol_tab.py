"""解く比べの表: python3 sol_tab.py。+Ut = U を得るまでの秒 (別の版の記録の目安) を足した値"""
import json
R = {}
for f in ("res_solve_mine.jsonl", "res_solve_GGo5.jsonl", "res_solve_s.jsonl"):
    for r in map(json.loads, open(f)): R[r["p"], r["arm"]] = r
def c(p, a):
    r = R.get((p, a))
    if not r: return "-"
    q = r["result"]; t = q.get("time") or r["wall"]; g = lambda x: "なし" if x is None else f"{x:.6g}"
    if q["status"] == "time_limit": return f"時間切れ 解 {g(q['objective'])} / 下界 {g(q['bound'])}"
    s = f"{t:.1f}" + (f" (+Ut {t + (r['Ut'] or 0):.1f})" if a != "a" else ""); return s + (" U が最適" if q["status"] == "infeasible" else "" if q["status"] == "optimal" else " " + q["status"])
print("| 問題 | U | Ut | a 元のまま | b 上限 U (解は探し直す) | s U より良い解だけ |\n|---|---|---|---|---|---|")
for p in dict.fromkeys(k[0] for k in R): u = R[p, "a"]; print("|", p, "|", f"{u['U']:.6g}", "|", f"{u['Ut']:.1f}" if u["Ut"] else "-", "|", " | ".join(c(p, a) for a in "abs"), "|")
