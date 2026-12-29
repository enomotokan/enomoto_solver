"""束の比べの得の上限と手間 (README の設計): python3 oracle.py roots.jsonl ログの置き場 [腕 fx]
後知恵: 腕の下界が良い、または下界が同じで手間が軽い問題だけ「残す」。比べの手間は、束のある問題でだけ、負けた側の始めの k 周の手間 (今の形のログから)。"""
import json, math, os, re, sys
D = {(d["p"], d["arm"]): d for d in map(json.loads, open(sys.argv[1]))}; L = sys.argv[2]; A = sys.argv[3] if len(sys.argv) > 3 else "fx"
gm = lambda v: math.exp(sum(map(math.log, v)) / len(v)); T = []
for (p, a), d in D.items():
    n = D.get((p, "0x"))
    if a != A or not n or "e" not in d or "e" not in n: continue
    f = " ".join(str(q["added"]) for q in d.get("stages", [])); nb = ("clique" in f) + ("implbd" in f)
    w0, w1 = n["e"][1] - n["b"][1], d["e"][1] - d["b"][1]; g0, g1 = n["e"][0] - n["b"][0], d["e"][0] - d["b"][0]
    tol = 1e-4 * max(1, abs(n["b"][0])); c = (g1 > 1.05 * g0 and g1 > g0 + tol) - (g1 < 0.95 * g0 and g1 < g0 - tol)
    t = open(f"{L}/{p}_0x.log", errors="replace").read(); t = t[t.find("FORMSTAGE root cuts begin"):t.find("FORMSTAGE root cuts end")]
    q = [float(x) for x in re.findall(r"^CUTTK round \d+ .*?total_tk (\d+)", t, re.M)] or [0.0]
    q = [x - q[0] for x in q] + [n["e"][1] - q[0]] if q[0] else [0, w0]
    T.append((nb, w1 / max(w0, 1), c, [q[min(k, len(q) - 1)] / max(w0, 1) for k in range(8)]))
print("問題", len(T), "束の数 0/1/2:", [sum(t[0] == i for t in T) for i in range(3)])
print("いつも残す: 手間 %.3f 良い %d 悪い %d" % (gm([t[1] for t in T]), sum(t[2] > 0 for t in T), sum(t[2] < 0 for t in T)))
keep = lambda t: t[0] and (t[2] > 0 or (t[2] == 0 and t[1] < 1)); O = [t[1] if keep(t) else 1.0 for t in T]
print("後知恵 (比べの手間なし): 残す %d 手間 %.3f 良い %d 悪い 0" % (sum(map(bool, map(keep, T))), gm(O), sum(t[2] > 0 for t in T)))
for k in (1, 2, 3, 6): print(f"比べの手間 k={k}: 全体の比 +束ごと {gm([1 + t[0] * t[3][k] for t in T]):.3f} / 束をまとめて 1 回 {gm([1 + bool(t[0]) * t[3][k] for t in T]):.3f} | 後知恵 + まとめて 1 回 {gm([o + bool(t[0]) * t[3][k] for o, t in zip(O, T)]):.3f}")
