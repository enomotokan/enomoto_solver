"""python3 ci_p58t.py 結果.jsonl... : P58 の t なし ÷ 既定の (秒 + 10) の比を、スレッド × 並びごとと並びをならした値で、問題を引き直した 95% 区間つきで出す。
解けた数、並びの半分を超えて同じ向きに 5% 以上動いた問題、両腕とも時間切れの組の下界・暫定解の違い、目的値の不一致も出す"""
import json, math, random, re, sys
R = {}
for f in sys.argv[1:]:
    for r in map(json.loads, open(f)):
        m = re.match(r"(.*?)(?:_q(\d))?$", r["problem"]); a = "not" if "RMB5" in "".join(r["env"]) else "def"
        R[r["threads"], m[1], int(m[2] or 0), a] = r["result"]
T = lambda x: 300.0 if x["status"] != "optimal" else min(300.0, x["time"])
def ci(v):
    random.seed(1); b = sorted(sum(random.choices(v, k=len(v))) / len(v) for _ in range(10000))
    return f"{math.exp(sum(v) / len(v)):.3f} [{math.exp(b[250]):.3f}, {math.exp(b[9750]):.3f}]"
for th in sorted({k[0] for k in R}):
    L = {}
    for (t, p, q, a) in R:
        if t == th and a == "def" and (t, p, q, "not") in R:
            L.setdefault(p, {})[q] = math.log((T(R[t, p, q, "not"]) + 10) / (T(R[t, p, q, "def"]) + 10))
    qs = sorted({q for d in L.values() for q in d})
    for q in qs:
        P = [p for p in L if q in L[p]]
        print(f"{th}T 並び {q}: {len(P)} 問 {ci([L[p][q] for p in P])} 解けた数 既定 {sum(R[th, p, q, 'def']['status'] == 'optimal' for p in P)} / t なし {sum(R[th, p, q, 'not']['status'] == 'optimal' for p in P)}")
    print(f"{th}T 並びをならす: {len(L)} 問 {ci([sum(d.values()) / len(d) for d in L.values()])}")
    for p, d in sorted(L.items(), key=lambda x: sum(x[1].values()) / len(x[1])):
        v = [math.exp(d[q]) for q in sorted(d)]
        if len(v) > 1 and (min(v) > 1.05 or max(v) < 0.95): print("  同じ向き", p, " / ".join(f"{x:.2f}" for x in v), " 秒", " ".join(f"{T(R[th, p, q, 'def']):.0f}→{T(R[th, p, q, 'not']):.0f}" for q in sorted(d)))
    for p, d in sorted(L.items()):
        for q in sorted(d):
            a, b = R[th, p, q, "def"], R[th, p, q, "not"]
            if a["status"] != "optimal" and b["status"] != "optimal": print("  時間切れ", p, q, "下界", a.get("bound"), b.get("bound"), "暫定解", a.get("objective"), b.get("objective"))
            elif a["status"] == b["status"] and abs(a["objective"] - b["objective"]) > 1e-4 * max(1, abs(a["objective"])): print("  目的値の不一致", p, q, a["objective"], b["objective"])
