"""根の始め・終わりで閉じた割合を比べる: python3 cmp.py [問題 ...]。根の LP の弱い側 (当方・COPT・HiGHS の最小。Optverse の最初の行は LP の前の自明な下界なので使わない) を 0、最適を 1 とした同じ物差し。当方は opt の走 (最適値つき) の root_lp_value・root_bound。"""
import json, sys
from pathlib import Path
D = Path(__file__).resolve().parent; P = json.load(open(D / "publog.json")); I = json.load(open(D.parent / "groups.json"))["info"]
W = {r["problem"]: r for r in map(json.loads, open(D.parent / "res.jsonl")) if r["arm"] == "opt"}
hit = lambda r, o: r["result"]["status"] in ("optimal", "infeasible") or (r["result"].get("bound") is not None and abs(r["result"]["bound"] - o) <= 1.001e-4 * max(1, abs(o)))
ps = sys.argv[1:] or [p for p, r in W.items() if not hit(r, I[p]["opt"])]
print("| 問題 | 最適 | 当方 根LP→根終→終 | COPT 根LP→根終 (秒、その時の解との差) ノード | Optverse 根LP→根終 ノード | HiGHS 根LP→根終 ノード |\n|" + "---|" * 6)
for p in ps:
    o = I[p]["opt"]; x = W[p]["result"]; q = P.get(p, {}); g = lambda s, k: ((q.get(s) or {}).get(k) or {})
    lps = [v for v in [x.get("root_lp_value"), *(g(s, "lp").get("bound") for s in ("copt", "highs"))] if v is not None and abs(v) < 1e29]; z = min(lps)
    c = lambda v: "—" if v is None or abs(v) > 1e29 else "100" if abs(o - z) < 1e-9 * max(1, abs(o)) else f"{100 * (v - z) / (o - z):.0f}"
    def s(n):
        a, b = g(n, "lp"), g(n, "root"); gi = "解なし" if b.get("inc") is None else f"解 +{100 * abs(b['inc'] - o) / max(1e-9, abs(o)):.0f}%"
        return f"{c(a.get('bound'))}→{c(b.get('bound'))} ({b.get('t')}s, {gi}) {(q.get(n) or {}).get('nodes')}"
    print(f"| {p} | {o:.6g} | {c(x.get('root_lp_value'))}→{c(x.get('root_bound'))}→{c(x.get('bound'))} | {s('copt')} | {s('optverse')} | {s('highs')} |")
