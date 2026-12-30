"""python3 widetab.py wide.jsonl [最小の上乗せ=0.01] → 公平な基準への上乗せの表 (閉じた差の割合)。成分に分かれる問題は成分の伸びと差を足して 1 問にする。"""
import json, sys
_a = sys.argv; sys.argv = ["x"]; import table as T; sys.argv = _a  # noqa: E702
R = {}
for l in open(sys.argv[1]):
    r = json.loads(l); R.setdefault(r["p"], []).append(r)
mn = float(sys.argv[2]) if len(sys.argv) > 2 else 0.01; K = ["H0", "H", "Hnov", "a112", "a118", "a119", "a104", "a124", "a125", "a125x", "a126", "a127", "a127x", "a128", "a129", "a130", "a130x", "a131", "a132"]; O = []; st = dict(err=0, nosol=0, ok=0, bad=0, nchk0=0)
for p, rs in R.items():
    st["bad"] += sum(sum(r.get("bad", {}).values()) for r in rs)
    g = [r for r in rs if "A" in r and r["A"]["base"]["gain"] is not None]
    if not g: st["err"] += 1; continue
    st["nchk0"] += all(r["nchk"] == 0 for r in g); D = 0; V = dict.fromkeys(["base"] + K, 0.0)
    for r in g:
        o = T.one({**r, "A": {"u.0": {"gain": 1e-9}}}, len(rs) > 1)
        if o is None: continue
        D += 1e-9 / o["u"][0]
        for k in V: v = r["A"].get(k, {}).get("gain"); V[k] = None if v is None or V[k] is None else V[k] + v
    if D == 0: st["nosol"] += 1; continue
    st["ok"] += 1; O.append((p, {k: None if v is None else min(1, v / D) for k, v in V.items()}, all(r["nchk"] == 0 for r in g)))
f = lambda v, b: "-" if v is None or b is None else f"{v - b:+.3f}"  # noqa: E731
print(st); print("| 問題 | 基準 | " + " | ".join(K) + " | 検査 |\n|" + "---|" * (len(K) + 3))
for p, V, nc in sorted(O, key=lambda t: -max((t[1][k] or 0) - (t[1]["base"] or 0) for k in K)):
    if max((V[k] or 0) - V["base"] for k in K) >= mn: print(f"| {p} | {V['base']:.3f} | " + " | ".join(f(V[k], V["base"]) for k in K) + f" | {'なし' if nc else '済'} |")
for k in K:
    n = [p for p, V, _ in O if V[k] is not None and V[k] - V["base"] >= mn]; print(k, "上乗せの問題の数", len(n))
