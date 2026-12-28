"""cg.py の出力 (<問題>.cg.cg) を、関数 (行内に展開された分も含む、fn= の単位) ごとの命令の割合の表にする。python3 cgtab.py <出力の場所> [行数]。
2 つの場所を渡すと (python3 cgtab.py <前> <後>) 合計と関数ごとの差を出す"""
import collections, glob, os, re, sys
def load(f):
    F = collections.Counter(); fn = None
    for l in open(f):
        if l.startswith("fn="): fn = re.sub(r"_core::|core::|alloc::", "", l[3:].strip()).replace("<mip::solver::Solver<simplex::mip_lp::TwoStageLp>>", "Solver")
        elif l[0].isdigit(): F[fn] += int(l.split()[1])
    return F
def rd(d): return {os.path.basename(f)[:-6]: load(f) for f in sorted(glob.glob(d + "/*.cg.cg"))}
A = rd(sys.argv[1]); P = list(A)
if len(sys.argv) > 2 and os.path.isdir(sys.argv[2]):
    B = rd(sys.argv[2])
    for p in P:
        if p not in B: continue
        a, b = sum(A[p].values()), sum(B[p].values()); print(f"{p}: {a/1e9:.3f} → {b/1e9:.3f} G ({100*(b/a-1):+.2f}%)")
        for k in sorted(set(A[p]) | set(B[p]), key=lambda k: -abs(A[p][k] - B[p][k]))[:6]: print(f"    {(B[p][k]-A[p][k])/a*100:+.2f}% {k[:120]}")
else:
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 40; T = {p: sum(A[p].values()) for p in P}
    print("| 関数 | 平均 % | " + " | ".join(P) + " |\n|---|" + "---:|" * (len(P) + 1)); print("| 合計 (G 命令) | | " + " | ".join(f"{T[p]/1e9:.1f}" for p in P) + " |")
    m = {k: sum(100 * A[p][k] / T[p] for p in P) / len(P) for k in set().union(*A.values())}
    for k in sorted(m, key=lambda k: -m[k])[:n]: print(f"| `{k[:110]}` | {m[k]:.1f} | " + " | ".join(f"{100*A[p][k]/T[p]:.1f}" for p in P) + " |")
