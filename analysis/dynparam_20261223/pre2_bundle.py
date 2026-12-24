"""sweep_pre2.md: 束 (b_all) と既定の直列の比べ。python3 pre2_bundle.py res.jsonl 既定の札 束の札 [道筋が同じ組の数]"""
import collections, json, math, statistics as st, sys
R = {(r["tag"], r["problem"], r["seed"]): r["result"] for r in map(json.loads, open(sys.argv[1]))}
A, B = sys.argv[2:4]; same = int(sys.argv[4]) if len(sys.argv) > 4 else 0
x, o, t, stt = [], [], [], []
for (tag, p, s), a in sorted(R.items()):
    b = R.get((B, p, s))
    if tag != A or not b: continue
    if a["status"] == b["status"] == "optimal":
        x.append((math.log((b["time"] + 1) / (a["time"] + 1)), p, s, round(a["time"], 1), round(b["time"], 1), a["nodes"] == b["nodes"]))
    elif a["status"] != b["status"]: stt.append((p, s, a["status"], round(a["time"]), b["status"], round(b["time"])))
    else: t.append((p, s, a.get("objective"), b.get("objective"), a.get("bound"), b.get("bound")))
def g(l, k=0):
    l = [v[0] for v in l] + [0.0] * k; m = sum(l) / len(l); e = st.stdev(l) / len(l) ** .5 if len(l) > 1 else 0
    return f"{math.exp(m):.4f} [{math.exp(m - 1.96 * e):.3f}, {math.exp(m + 1.96 * e):.3f}] ({len(l)} 組)"
print("両方最適の時間比 (+1 秒)", g(x)); 
if same: print(" 道筋が同じ組も 1 と数えて", g(x, same))
for s in sorted({v[2] for v in x}): print("  種", s, g([v for v in x if v[2] == s]))
by = collections.defaultdict(list)
for v in x: by[v[1]].append(v[0])
print("  問題ごとに平均してから", g([(sum(l) / len(l),) for l in by.values()]))
print("状態が違う", stt)
eq = lambda a, b: a == b or (a is not None and b is not None and abs(a - b) <= 1e-6 * max(1, abs(a)))
inf = lambda v: math.inf if v is None else v
print("時間切れ", len(t), "最良の解: 良い", [v[:4] for v in t if not eq(v[2], v[3]) and inf(v[3]) < inf(v[2])], "\n  悪い", [v[:4] for v in t if not eq(v[2], v[3]) and inf(v[3]) > inf(v[2])])
gp = [((abs(v[2] - v[4]) / max(1, abs(v[2]))), abs(v[3] - v[5]) / max(1, abs(v[3]))) for v in t if None not in v]
print("  最後のギャップの比 (+1e-4)", round(math.exp(sum(math.log((b + 1e-4) / (a + 1e-4)) for a, b in gp) / len(gp)), 4) if gp else None)
if "-v" in sys.argv: [print("  ", *v[1:]) for v in sorted(x)]
