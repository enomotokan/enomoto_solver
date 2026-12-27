"""MPS の行 (ROWS の順、目的の行は先頭のまま) と列 (COLUMNS の順) を乱数で並べ替えた、数学的に同じ問題を書く。

使い方: python3 -I permute_mps.py 元.mps 先.mps 種 [r|c|n]
- 終わりに r を付けると行だけ、c を付けると列だけを並べ替える (並びは、付けないときの行・列の並びと同じ)。
- n を付けると並べ替えず、書き方だけを同じにする (書き直しだけで変わらないことの確かめ)。
- 乱数は random.Random(f"{種}:{元のファイル名}") (問題ごとに決まった並べ替え)。
- 列の中の非零の並びは、新しい行の順に並べ直す。
- 整数の列は 1 列ずつ MARKER で囲む (元の MARKER の名前は使わない)。
- RHS・RANGES・BOUNDS などはそのまま写す (名前で引くので順は問題にならない)。
analysis/frac_20261226 (目的の正規化の確かめ、親の依頼): 並べ替えでも P58 の比が変わるかを見る確かめ用の組を作る。
"""
import random, sys, os
src, dst, seed = sys.argv[1], sys.argv[2], sys.argv[3]
only = sys.argv[4] if len(sys.argv) > 4 else ''
rng = random.Random(f"{seed}:{os.path.basename(src)}")
head, rows, obj, cols, colorder, tail = [], [], None, {}, [], []
sec = None; integ = False
with open(src) as f:
    for line in f:
        if line[:1] not in (' ', '\t') and line.strip():
            sec = line.split()[0]
            if sec in ('NAME', 'OBJSENSE', 'OBJSENSE\n') or sec not in ('ROWS', 'COLUMNS'):
                if sec not in ('ROWS', 'COLUMNS'):
                    (head if not rows and not cols else tail).append(line)
            continue
        if not line.strip():
            continue
        t = line.split()
        if sec == 'ROWS':
            if t[0] == 'N' and obj is None:
                obj = (t[0], t[1])
            else:
                rows.append((t[0], t[1]))
        elif sec == 'COLUMNS':
            if "'MARKER'" in line:
                integ = "'INTORG'" in line
                continue
            c = t[0]
            if c not in cols:
                cols[c] = [integ, []]; colorder.append(c)
            for i in range(1, len(t) - 1, 2):
                cols[c][1].append((t[i], t[i + 1]))
        elif sec is not None:
            (head if not rows and not cols else tail).append(line)
rows0 = rows[:]; rng.shuffle(rows)
if only in ('c', 'n'):
    rows = rows0
rank = {obj[1]: -1}
for k, (_, r) in enumerate(rows):
    rank[r] = k
order = colorder[:]; rng.shuffle(order)
if only in ('r', 'n'):
    order = colorder
with open(dst + '.part', 'w') as g:
    for l in head:
        g.write(l)
    g.write('ROWS\n')
    g.write(f' {obj[0]}  {obj[1]}\n')
    for ty, r in rows:
        g.write(f' {ty}  {r}\n')
    g.write('COLUMNS\n')
    m = 0
    for c in order:
        it, ent = cols[c]
        ent = sorted(ent, key=lambda e: rank[e[0]])
        if it:
            g.write(f"    M{m}  'MARKER'  'INTORG'\n")
        for r, v in ent:
            g.write(f'    {c}  {r}  {v}\n')
        if it:
            g.write(f"    M{m}  'MARKER'  'INTEND'\n"); m += 1
    for l in tail:
        g.write(l)
os.rename(dst + '.part', dst)
