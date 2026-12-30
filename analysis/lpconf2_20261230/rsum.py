"""根の比べ: python3 rsum.py <結果.jsonl> [腕...]。腕と `s` の下界の差 (残りのギャップの %) と、0-1 でない列を含む式の数"""
import json, sys
from pathlib import Path
M = Path(__file__).resolve().parents[2]
S = {t[1]: float(t[2]) for t in (l.split() for l in open(M / "scripts/miplib2017-v31.solu")) if len(t) > 2}
R = {(r["p"], r["arm"]): r["ends"][0] for r in map(json.loads, open(sys.argv[1])) if r["ends"]}
A = sys.argv[2:] or ["sb", "sgb"]; C = {a: [[], []] for a in A}; T = {a: [] for a in A}
print("問題 | 切 | 止まり | s | " + " | ".join(f"{a}−s (ループの手間の比, 候補 [整数の文字の矛盾, 1, 2, 3+ 文字の境界], 選ばれた数, 効いた数)" for a in A))
for p in sorted({p for p, _ in R}):
    n, s = R.get((p, "n")), R.get((p, "s"))
    if not n or not s: print(p, "欠け"); continue
    g = abs(S[p] - n["obj"]); sg = 1 if S[p] >= n["obj"] else -1
    if g < 1e-6 * max(1, abs(S[p])): continue
    d = lambda r: 100 * sg * (r["obj"] - n["obj"]) / g
    o = []
    for a in A:
        r = R.get((p, a))
        if not r: o.append("欠け"); continue
        x = d(r) - d(s); e = r["ext"] + [0] * (7 - len(r["ext"])); T[a].append((r["loop_tk"] / s["loop_tk"], sum(e[:4]) > 0))
        if abs(x) >= 1 and e[6] > 0: C[a][x < 0].append(p)
        o.append(f"{x:+.2f} ({T[a][-1][0]:.2f}, {[int(v) for v in e[:4]]}, {int(e[6])}, {int(e[4])})")
        if d(r) > 100.01: o[-1] += " **最適値を越えた**"
        if r["inc_drop"]: o[-1] += f" **暫定解を破る {r['inc_drop']}**"
    print(p, "|", f"{n['obj']:.7g}", "|", s["end"], "|", f"{d(s):+.2f}", "|", " | ".join(o))
import math
for a in A:
    t = {p for p in C[a][0] + C[a][1] if any("time" in R[p, b]["end"] for b in ("n", "s", a))}
    print(f"  時間で止まった問題 {sorted(t)} を除くと 上 {len(set(C[a][0]) - t)} 下 {len(set(C[a][1]) - t)}")
    q = [math.log(t) for t, u in T[a] if u]
    print(f"{a}: s より 1% 以上 上 {len(C[a][0])} {C[a][0]} 下 {len(C[a][1])} {C[a][1]}、式の候補が出た {len(q)} 問の手間の比 {math.exp(sum(q)/max(1,len(q))):.3f}")
