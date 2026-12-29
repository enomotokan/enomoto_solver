"""段 3 の線の近くの確かめ: python3 robust.py。標本 10 ノード以上・打ち切り値なし・D に足した分だけで見た「効く問題」と、腕の手間"""
import glob, json, statistics as st
from pathlib import Path
J = lambda f, at: [json.loads(s.split("ENUMREL: ")[1]) for s in open(f) if f'"at":"{at}"' in s]
P = json.loads(Path("../rltcount_20261228/problems.json").read_text()); hard = set(P["hard"])
R = {}
for f in sorted(glob.glob("tree/*.txt")):
    e = [d for d in J(f, "end") if d["nodes"]]
    if e: R[Path(f).stem] = (max(e, key=lambda d: d["nodes"]), any(d.get("cutoff") for d in J(f, "root")))
AR = ["A", "As", "Bi", "Bo", "C", "P", "ABCP", "D", "all"]
def eff(d, a, sub=None):
    x = [d[a][i] - (d[sub][i] if sub else 0) for i in (0, 1)]
    return x[0] >= 0.01 * max(d["free"], 1) or x[1] >= 0.01 * d["nodes"]
for a in AR:
    for t, c in [("全部", lambda d, k: True), ("10 ノード以上", lambda d, k: d["nodes"] >= 10), ("10 ノード以上・打ち切り値なし", lambda d, k: d["nodes"] >= 10 and not k)]:
        L = [n for n, (d, k) in R.items() if c(d, k) and eff(d, a)]; print(a, t, len(L), "18 問中", len(hard & set(L)), L if t == "10 ノード以上・打ち切り値なし" else "")
L = [n for n, (d, k) in R.items() if eff(d, "all", "D")]; print("D に ABCP を足して増える分が線を越える", len(L), L)
L = [n for n, (d, k) in R.items() if eff(d, "all", "ABCP")]; print("ABCP に D を足して増える分が線を越える", len(L), L)
print("1 ノードあたりの ms (A, ABCP, D) と、木の 1 ノードの ms (診断を除く)、A の本数と働いた本数")
q = {"A": [], "ABCP": [], "D": []}
for n, (d, k) in R.items():
    tn = (d["secs"][1] - d["secs"][0]) / d["seen"] * 1e3; m = {a: d[a][3] / d["nodes"] * 1e3 for a in q}
    for a in q: q[a].append(m[a] / tn)
    if eff(d, "A") or eff(d, "D"): rf = d["rel_fired"]; print(f"{n:28} {m['A']:8.3f} {m['ABCP']:8.3f} {m['D']:8.3f} | {tn:9.1f} | {rf[0][0]+rf[6][0]} {rf[0][1]+rf[6][1]} 節 D {rf[5]}")
print("手間 ÷ 木の 1 ノード 中央値", {a: round(st.median(v), 4) for a, v in q.items()}, "最大", {a: round(max(v), 3) for a, v in q.items()})
F = [sum(d["rel_fired"][k][i] for d, _ in R.values() for k in (0, 6)) for i in (0, 1)]; print("A の本数と働いた本数の合計", F, "D", [sum(d["rel_fired"][5][i] for d, _ in R.values()) for i in (0, 1)])
