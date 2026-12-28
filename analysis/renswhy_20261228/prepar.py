"""8 節: 前処理の後の形 (MPS) に残っている、見逃しの候補を数えて例を出す。
- 平行な行: 非零の位置が同じで係数が比例する行の組
- 2 列の等式 (doubleton equation) と、連続列 1 本だけの等式 (free column substitution の候補)
- 2 行だけに出る連続列 (Fourier-Motzkin の候補: 列の箱が自由に近く、2 行で符号が逆)
使い方: python3 prepar.py 前処理の後.mps"""
import sys, collections
sec = None; rows = {}; A = collections.defaultdict(dict); integ = False; isint = {}; rhs = {}; rng = {}; bnd = {}
for l in open(sys.argv[1]):
    if not l.startswith(' '): sec = l.split()[0] if l.strip() else sec; continue
    t = l.split()
    if sec == 'ROWS': rows[t[1]] = t[0]
    elif sec == 'COLUMNS':
        if 'MARKER' in l: integ = "'INTORG'" in l; continue
        isint[t[0]] = integ
        for k in range(1, len(t) - 1, 2):
            if rows.get(t[k]) != 'N': A[t[k]][t[0]] = float(t[k + 1])
    elif sec == 'RHS':
        for k in range(1, len(t) - 1, 2): rhs[t[k]] = float(t[k + 1])
    elif sec == 'RANGES':
        for k in range(1, len(t) - 1, 2): rng[t[k]] = float(t[k + 1])
    elif sec == 'BOUNDS':
        b = bnd.setdefault(t[2], [0.0, float('inf')]); v = float(t[3]) if len(t) > 3 else None
        if t[0] == 'UP': b[1] = v
        elif t[0] == 'LO': b[0] = v
        elif t[0] == 'FX': b[0] = b[1] = v
        elif t[0] == 'BV': b[0], b[1] = 0.0, 1.0
        elif t[0] == 'FR': b[0], b[1] = -float('inf'), float('inf')
        elif t[0] == 'MI': b[0] = -float('inf')
        elif t[0] == 'PL': b[1] = float('inf')
fixed = {c for c, b in bnd.items() if b[1] <= b[0] + 1e-9}
R = {}
for r, d in A.items():
    d = {c: v for c, v in d.items() if c not in fixed and v != 0}
    if d: R[r] = d
cols = collections.defaultdict(list)
for r, d in R.items():
    for c, v in d.items(): cols[c].append(r)
print(sys.argv[1], '行', len(R), '列', len(cols))
# 平行な行
sig = collections.defaultdict(list)
for r, d in R.items():
    ks = sorted(d); s = d[ks[0]]
    sig[tuple((k, round(d[k] / s, 9)) for k in ks)].append(r)
par = [g for g in sig.values() if len(g) > 1]
print('平行な行の組', len(par), '行の数', sum(len(g) for g in par), '例', [(g, rows[g[0]], [rows[x] for x in g]) for g in par[:5]])
for g in par[:5]:
    print('   ', [(x, rows[x], R[x], rhs.get(x, 0.0), rng.get(x)) for x in g][:3])
# 2 列の等式・連続列 1 本の等式
deq = [r for r, d in R.items() if rows[r] == 'E' and len(d) == 2 and r not in rng]
print('2 列の等式', len(deq), '例', [(r, R[r], rhs.get(r, 0.0), [(c, isint.get(c), bnd.get(c)) for c in R[r]]) for r in deq[:5]])
# 2 行だけに出る連続列
fm = [c for c, rs in cols.items() if not isint.get(c) and len(rs) == 2]
print('2 行だけに出る連続列', len(fm), '例', [(c, bnd.get(c, [0, float('inf')]), [(r, rows[r], R[r][c], len(R[r])) for r in cols[c]]) for c in fm[:5]])
one = [c for c, rs in cols.items() if not isint.get(c) and len(rs) == 1]
print('1 行だけに出る連続列', len(one), '例', [(c, bnd.get(c, [0, float('inf')]), [(r, rows[r], R[r][c], len(R[r])) for r in cols[c]]) for c in one[:5]])
# 1 行だけに出る連続列のうち、行から上の箱 (費用が負のとき) または下の箱 (費用が正のとき) が出る (箱が効かない) もの:
# その行は最適な解で等号になるので、行を等式にして列を消せる (HiGHS の規則 8・5 の形)
obj = {}
sec = None
for l in open(sys.argv[1]):
    if not l.startswith(' '): sec = l.split()[0] if l.strip() else sec; continue
    t = l.split()
    if sec == 'COLUMNS' and 'MARKER' not in l:
        for k in range(1, len(t) - 1, 2):
            if rows.get(t[k]) == 'N': obj[t[0]] = float(t[k + 1])
def bd(c): return bnd.get(c, [0.0, 1.0 if isint.get(c) and c not in bnd else float('inf')])
imp = []
for c in one:
    r = cols[c][0]; a = R[r][c]; o = obj.get(c, 0.0)
    if rows[r] != 'L' or o == 0: continue
    # 行: a x + Σ b y ≤ rhs。a > 0 なら x ≤ (rhs − min Σ b y) / a
    mn = sum(b * (bd(y)[0] if b > 0 else bd(y)[1]) for y, b in R[r].items() if y != c)
    if a > 0 and o < 0 and (rhs.get(r, 0.0) - mn) / a <= bd(c)[1] + 1e-9: imp.append(c)
print('1 行だけの連続列で、費用の向きの箱が行から出るもの (行を等式にして消せる)', len(imp), '例', imp[:8])
