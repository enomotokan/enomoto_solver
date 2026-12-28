"""1T の最後の解の良し悪し (試作 rot と既定 def)。python3 tabinc.py。前半 10 問が判定用、後ろの 5 問は参考 (jobs_inc_1t.json の順)。"""
import json, math, re, statistics as st
def pq(s):
    m = re.search(r"/([^/]*)_q(\d)\.mps", s); return (m[1], int(m[2])) if m else (s, 0)
D = {(r["tag"], *pq(r["problem"])): r["result"] for r in map(json.loads, open("res_inc.jsonl"))}
P = list(dict.fromkeys(pq(j[0])[0] for j in json.load(open("jobs_inc_1t.json"))))
for name, G in (("新しい 10 問 (判定)", P[:10]), ("前に差の出た 5 問 (参考)", P[10:])):
    S = []; A = []; run = [0, 0, 0]
    print("##", name)
    for p in G:
        w = []; g = []; c = []
        for q in (0, 1, 2):
            a, b = D.get(("def", p, q)), D.get(("rot", p, q))
            if a is None or b is None: c.append("まだ"); continue
            x, y = (math.inf if r.get("objective") is None else r["objective"] for r in (a, b))
            e = 1e-6 * max(1, abs(x)) if x < math.inf else 0
            w.append(1 if y < x - e else -1 if y > x + e else 0); run[1 - w[-1]] += 1
            if max(x, y) < math.inf: g.append((y - x) / max(1, abs(x)))
            c.append(f"{x:.8g}→{y:.8g}{' 良' if w[-1] > 0 else ' 悪' if w[-1] < 0 else ''}{'' if a['status'] == b['status'] == 'time_limit' else ' (' + a['status'][:4] + f" {a['time']:.0f}→" + b['status'][:4] + f" {b['time']:.0f})"}")
        S.append(sum(w)); A += [st.mean(g)] if g else []
        print(f"  {p}: " + " | ".join(c))
    u, d = sum(s > 0 for s in S), sum(s < 0 for s in S); n = u + d
    pv = min(1, 2 * sum(math.comb(n, i) for i in range(min(u, d) + 1)) / 2 ** n) if n else 1
    print(f"  走ごと 良い/同じ/悪い {run} | 問題ごと 良い {u} 悪い {d} 同じ {len(S) - n} (符号検定 両側 p = {pv:.3f}) | 差の平均 {100 * st.mean(A):+.3f}%" if A else "")
