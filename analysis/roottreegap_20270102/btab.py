"""B の表: python3 btab.py → btab.md。根の終わりの閉じ % (A と同じ物差し)。"""
import json
from common import *; from shape import T, pct
R = {(r["problem"], r["arm"]): r for r in map(json.loads, open(D / "rootforce.jsonl"))}; U = {(r["problem"], r["arm"]): r for r in map(json.loads, open(D / "ourroot.jsonl"))}; L = {r["problem"]: r for r in map(json.loads, open(D / "lap.jsonl"))}
P = B + ["neos-3024952-loue", "neos-5195221-niemur", "leo1", "uct-subprob", "lotsize"]; cop = {p: [r[3] for r in T[p]["copt"] if r[1] == 0 and r[3] is not None][-1] for p in P}; A = []
for _, a in R:
    if a not in A: A.append(a)
q = lambda p, v: "—" if v is None else "未" if v < -1e15 or pct(p, v) < -100 else f"{pct(p, v):.0f}"
O = ["| 力 | " + " | ".join(short(p)[:12] for p in P) + " | 差の半分以上を埋めた |", "|---|" + "---|" * (len(P) + 1), "| COPT の根 | " + " | ".join(q(p, cop[p]) for p in P) + " | |"]
def row(nm, V):
    b = {p: R.get((p, "none"), {}).get("lb") for p in P}; h = [short(p) for p in P if V.get(p) is not None and b[p] is not None and pct(p, cop[p]) - pct(p, b[p]) > 1 and pct(p, V[p]) - pct(p, b[p]) >= .5 * (pct(p, cop[p]) - pct(p, b[p]))]; O.append(f"| {nm} | " + " | ".join(q(p, V.get(p)) for p in P) + f" | {len(h)}: {'・'.join(h)} |")
for a in ("def", "long", "longmr"): row("当方 1T " + a, {p: U[p, a]["root_bound"] for p in P if (p, a) in U})
for a in A: row(a, {p: R[p, a]["lb"] for p in P if (p, a) in R})
row("lap (選言の閉包)", {p: L[p]["lb"] for p in L})
(D / "btab.md").write_text("\n".join(O) + "\n"); print("\n".join(O))
print({(short(p), a): (r["status"], r["t"]) for (p, a), r in R.items() if r["status"] in ("infeasible", "optimal")}); print({short(p): (r["nJ"], r["stop"]) for p, r in L.items()})
