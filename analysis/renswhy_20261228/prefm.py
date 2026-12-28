"""8 節: 前処理の後の形に残った、費用 0 の連続列の Fourier-Motzkin 消去の候補を数える。
当方の fmelim の条件 (作る行の非零と行の数がどちらも元を超えず、少なくとも一方が減る) と、HiGHS の isReduction に近い条件
(非零だけを見る。上下限の行も 1 本と数える) を、行を実際に作らずに見積もりで比べる (見積もり: 組ごとの非零 = 2 行の和集合 − 1)。
使い方: python3 prefm.py 前処理の後.mps 当方だけの列の一覧"""
import sys, collections
sec = None; rows = {}; R = collections.defaultdict(dict); obj = {}; bnd = {}; isint = {}; integ = False
for l in open(sys.argv[1]):
    if not l.startswith(' '): sec = l.split()[0] if l.strip() else sec; continue
    t = l.split()
    if sec == 'ROWS': rows[t[1]] = t[0]
    elif sec == 'COLUMNS':
        if 'MARKER' in l: integ = "'INTORG'" in l; continue
        isint[t[0]] = integ
        for k in range(1, len(t) - 1, 2):
            if rows[t[k]] == 'N': obj[t[0]] = float(t[k + 1])
            elif float(t[k + 1]) != 0: R[t[k]][t[0]] = float(t[k + 1])
    elif sec == 'BOUNDS':
        b = bnd.setdefault(t[2], [0.0, float('inf')]); v = float(t[3]) if len(t) > 3 else None
        if t[0] == 'UP': b[1] = v
        elif t[0] == 'LO': b[0] = v
        elif t[0] == 'FX': b[0] = b[1] = v
fixed = {c for c, b in bnd.items() if b[1] <= b[0] + 1e-9}
for r in R: R[r] = {c: v for c, v in R[r].items() if c not in fixed}
cols = collections.defaultdict(list)
for r, d in R.items():
    for c in d: cols[c].append(r)
only = {'C' + l.strip()[1:] for l in open(sys.argv[2])}
st = collections.Counter(); ex = collections.defaultdict(list)
for c in only:
    if isint.get(c) or obj.get(c, 0) != 0: st['費用あり・整数'] += 1; continue
    rs = cols[c]
    if any(rows[r] == 'E' for r in rs): st['等式に出る'] += 1; continue
    # 行の向き (<= に直したときの c の係数の符号)
    P, M = [], []
    for r in rs:
        a = R[r][c] * (-1 if rows[r] == 'G' else 1)
        if rows[r] in 'LG': (P if a > 0 else M).append(r)
        else: st['範囲行'] += 1
    b = bnd.get(c, [0.0, float('inf')])
    # NOBND=1: 列の上下限が行から出る (暗に自由) とみて、上下限の行を足さない (HiGHS が暗に自由な列だけを扱う場合の見積もり)
    import os
    nob = os.environ.get('NOBND') == '1'
    Pb = P + (['UB'] if b[1] < float('inf') and not nob else []); Mb = M + (['LB'] if b[0] > -float('inf') and not nob else [])
    if not P or not M:
        st['片側だけ (双対の固定の担当)'] += 1; ex['片側'].append(c); continue
    nz = lambda r: len(R[r]) if r in R else 1
    new_rows = len(Pb) * len(Mb); old_rows = len(rs)
    new_nz = sum(len(set(R.get(p, {c: 1})) | set(R.get(m, {c: 1}))) - 1 for p in Pb for m in Mb)
    old_nz = sum(nz(r) for r in rs)
    hs_ok = new_nz <= old_nz  # HiGHS に近い (非零だけ)
    us_ok = new_nz <= old_nz and new_rows <= old_rows and (new_nz < old_nz or new_rows < old_rows)
    k = ('当方も消す' if us_ok else ('HiGHS 形だけ消す' if hs_ok else 'どちらも消さない'))
    st[k] += 1; ex[k].append((c, len(Pb), len(Mb), old_rows, new_rows, old_nz, new_nz))
print(sys.argv[1], dict(st))
for k in ('HiGHS 形だけ消す', 'どちらも消さない', '当方も消す'):
    print(' ', k, ex[k][:5])
