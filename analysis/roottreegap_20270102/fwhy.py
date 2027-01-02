"""必ずやり直した走で、段ごとに (木の始めの下界 → 5 節ほど後 → 段の終わりの下界) を閉じ % で: python3 fwhy.py → fwhy.md。既定の走も同じ形で並べる。やり直しの手間 = 段の終わりから次の木の始めまでの秒。"""
import gzip, json, re
from common import *; from shape import pct
R = [json.loads(l) for l in open(D / "force.jsonl")]; O = ["| 問題 | T | 種 | 腕 | 段ごと: 木の始め → 段の終わり 閉じ % (節、木の秒、次の木までの秒) |", "|---|---|---|---|---|"]
for r in sorted(R, key=lambda r: (r["th"], r["problem"], r["seed"], r["arm"])):
    L = [l.strip() for l in gzip.open(D / f"logs/force{r['th']}_{r['problem']}_{r['arm']}_{r['seed']}.log.gz", "rt")]; S = {}; lastu = None; st = {}; ends = {}
    for l in L:
        if m := re.match(r"TCTRACE outer (\S+) solve \S+ restarts (\d+) nodes (\d+) open (\d+) glb (\S+) ub (\S+)", l):
            t, k, n, o, g, u = float(m[1]), int(m[2]), int(m[3]), int(m[4]), float(m[5]), float(m[6])
            lastu = u if u < 1e50 else lastu
            if g < 1e50 and not (o == 0 and n > 1): S.setdefault(k, []).append((t, n, g, u))
        elif m := re.match(r"TRSTAT: tree start outer (\S+) .*restarts (\d+)", l): st[int(m[2])] = float(m[1])
    if not S: continue
    j = next(json.loads(l) for l in L if l.startswith("{")); lim = r["bound"] + 1e-6 * max(1, abs(r["bound"])); off = {k: 0.0 for k in S}; u = lastu or 1e50
    if r["obj"] is not None and u < 1e50: d = u - r["obj"]; off = {k: d if abs(d) > 1e-3 * max(1, abs(r["obj"])) or k == max(S) else 0.0 for k in S}
    Q = []
    for k in sorted(S):
        v = S[k]; a = v[1] if len(v) > 1 else v[0]; e = v[-1]; nx = st.get(k + 1); z = [pct(r["problem"], x[2] - off[k]) for x in (a, e)]; Q.append(f"{z[0]:.1f} → {z[1]:.1f} ({e[1]}節、{e[0] - st.get(k, v[0][0]):.0f}s" + (f"、{nx - e[0]:.0f}s)" if nx else ")"))
    O.append(f"| {short(r['problem'])} | {r['th']} | {r['seed']} | {r['arm']} | " + " ▸ ".join(Q) + f" ▸ 終 {pct(r['problem'], r['bound']):.1f} |")
(D / "fwhy.md").write_text("\n".join(O) + "\n"); print("\n".join(O))
