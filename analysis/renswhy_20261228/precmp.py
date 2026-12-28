"""8 節: 前処理の後の形の突き合わせ。入力 (サブ MIP の h1.mps、列名 c<j>)・HiGHS の presolved.mps (残った列は元の名前)・
当方の DUMP_PRESOLVED (列は消さずに固定、名前 C<j> は入力の j 番目) を読み、列の残り方の差を数えて例を出す。
使い方: python3 precmp.py 入力.mps highs_presolved.mps ours.mps (HiGHS の列・行の元の番号は presolved.map から読む)"""
import sys
def rd(f):
    sec = None; rows = {}; cols = {}; integ = False; rhs = {}; rng = {}; bnd = {}
    for l in open(f):
        if not l.startswith(' '):
            sec = l.split()[0] if l.strip() else sec; continue
        t = l.split()
        if sec == 'ROWS': rows[t[1]] = t[0]
        elif sec == 'COLUMNS':
            if 'MARKER' in l: integ = "'INTORG'" in l; continue
            c = cols.setdefault(t[0], {'int': integ, 'a': {}})
            for k in range(1, len(t) - 1, 2): c['a'][t[k]] = float(t[k + 1])
        elif sec == 'RHS':
            for k in range(1, len(t) - 1, 2): rhs[t[k]] = float(t[k + 1])
        elif sec == 'RANGES':
            for k in range(1, len(t) - 1, 2): rng[t[k]] = float(t[k + 1])
        elif sec == 'BOUNDS':
            b = bnd.setdefault(t[2], [0.0, float('inf')])
            v = float(t[3]) if len(t) > 3 else None
            if t[0] == 'UP': b[1] = v
            elif t[0] == 'LO': b[0] = v
            elif t[0] == 'FX': b[0] = b[1] = v
            elif t[0] == 'BV': b[0], b[1] = 0.0, 1.0
            elif t[0] == 'FR': b[0], b[1] = -float('inf'), float('inf')
            elif t[0] == 'MI': b[0] = -float('inf')
            elif t[0] == 'PL': b[1] = float('inf')
    for n, c in cols.items():
        c['lb'], c['ub'] = bnd.get(n, [0.0, 1.0 if c['int'] and n not in bnd else float('inf')])
    return rows, cols, rhs, rng
inp, hs, us = (rd(f) for f in sys.argv[1:4])
names = list(inp[1])
ours_free = {names[int(n[1:])] for n, c in us[1].items() if c['ub'] > c['lb'] + 1e-9 and any(v != 0 for r, v in c['a'].items() if us[0].get(r) != 'N')}
mp = {}
for l in open(sys.argv[2].replace('.mps', '.map')):
    k, a, b = l.split(); mp[(k, a)] = int(b)
hs_cols = {names[mp[('c', n[1:])]] for n in hs[1]}
print('入力 列', len(names), '行', sum(v != 'N' for v in inp[0].values()))
print('HiGHS 残った列', len(hs_cols), '当方 残った列 (固定でなく、行に現れる)', len(ours_free))
a = sorted(ours_free - hs_cols, key=lambda s: int(s[1:])); b = sorted(hs_cols - ours_free, key=lambda s: int(s[1:]))
print('当方だけに残った列', len(a), '(整数', sum(inp[1][n]['int'] for n in a), ')  HiGHS だけに残った列', len(b))
print('例 当方だけ:', a[:15]); print('例 HiGHS だけ:', b[:15])
open(sys.argv[3] + '.only_ours.txt', 'w').write('\n'.join(a) + '\n')
