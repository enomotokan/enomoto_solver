"""c だけが消せる短い行について、含む長い行 (PROPROW なしの LP) が既定の LP でどう書き換わったかを見る: python3 -I coverwhy.py PROPROWなし.mps 既定.mps (どちらも拡張なし)"""
import collections, sys
def load(f):
    R = {}; sec = ""; T = {}
    for l in open(f):
        if l[0] not in " \t": sec = l.split()[0]; continue
        t = l.split()
        if sec == "ROWS": T[t[1]] = t[0]; R[t[1]] = {}
        elif sec == "COLUMNS" and "MARKER" not in l:
            for r, v in zip(t[1::2], t[2::2]): R[r][t[0]] = float(v)
        elif sec == "RHS":
            for r, v in zip(t[1::2], t[2::2]): T[r] = (T[r], float(v)) if isinstance(T[r], str) else T[r]
    return [(tuple(sorted(v.items())), *(T[r] if not isinstance(T[r], str) else (T[r], 0.0))) for r, v in R.items() if T[r] != "N" and T[r][0] != "N"]
O, F = load(sys.argv[1]), load(sys.argv[2]); print(len(O), len(F)); pk = lambda x: x[1] in "LE" and all(abs(v) == 1 for _, v in x[0]) and x[2] + sum(v < 0 for _, v in x[0]) == 1  # 文字 (列, 符号) の集合詰め
sF = set(F); by = collections.defaultdict(list); L = [(frozenset(x[0]), x) for x in O if pk(x)]
for i, (s, _) in enumerate(L):
    for c in s: by[c].append(i)
C = collections.Counter(); bf = collections.defaultdict(list)
for i, x in enumerate(F):
    for c, _ in x[0]: bf[c].append(i)
eq = collections.Counter(); seen = set()
for i, (s, x) in enumerate(L):
    if x not in sF or x[1] != "L": continue
    m = min((by[c] for c in s), key=len); K = [k for k in m if k != i and len(L[k][0]) > len(s) and s <= L[k][0]]
    if not K: continue
    k = max(K, key=lambda k: len(L[k][0])); D = L[k]
    if D[1] in sF: C["長い行がそのまま残る"] += 1; continue
    C["長い行が書き換わった"] += 1
    if k in seen: continue
    seen.add(k); h = collections.Counter(j for c, _ in D[0] for j in bf[c] if F[j] not in seen); best = []; q = dict(D[0])
    for j, n in h.most_common(6):
        r = dict(F[j][0]); best.append((sum(abs(r.get(c, 0) - q.get(c, 0)) for c in set(r) | set(q)), F[j]))
    d, y = min(best, key=lambda t: t[0]); C["書き換え後の形", y[1], y[2], tuple(sorted(collections.Counter(v for _, v in y[0]).items()))[:3] and tuple(sorted({v for _, v in y[0]}))] += 1
    if len(seen) <= 4:
        r = dict(y[0]); df = {c: r.get(c, 0) - q.get(c, 0) for c in set(r) | set(q) if r.get(c, 0) != q.get(c, 0)}
        print("短", len(s), "長", len(D[0]), D[1][1:], "→", len(r), y[1:], "差", len(df), collections.Counter(df.values()))
        for j, _ in collections.Counter(j for c in df for j in bf[c]).most_common(3): print("    差に似た行", len(F[j][0]), F[j][1:], collections.Counter(v for _, v in F[j][0]), "共通", sum(c in df for c, _ in F[j][0]))
print(*C.most_common(12), sep="\n")
