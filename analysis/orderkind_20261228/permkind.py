"""MPS の行と列を、「種類」を保つ・崩す決まった混ぜ方で並べ替えた、数学的に同じ問題を書く (段 1)。
使い方: python3 -I permkind.py 元.mps 先の接頭辞 種 [種 ...]   → 先の接頭辞__<混ぜ方><種>.mps
混ぜ方 (乱数は「種:元のファイル名」で決める。e は frac_20261226/permute_mps.py と同じ並べ替え。a・b はその行だけ・列だけ):
  a 行だけ全部混ぜる / b 列だけ全部混ぜる / e 両方全部混ぜる
  c 種類の並び (何番目がどの種類か) はそのまま、同じ種類の行どうし・列どうしだけを入れ替える
  d 種類ごとに 1 つの塊に集め、塊の中は元の順のまま、塊の順だけを乱数にする
種類 (名前を使わず中身だけで決める粗い組。次数は round(log2) の段):
  列 = (整数か, 上下限の形, 次数の段, 目的の係数の符号)、行 = (型, 次数の段, 係数の形 (±1 同符号・±1 両符号・絶対値が同じ・その他))
標準出力に、種類の数と、元の並びでの連なり (同じ種類が続く塊) の数を 1 行の JSON で出す。"""
import json, math, os, random, sys
src, pre, seeds = sys.argv[1], sys.argv[2], sys.argv[3:]
head, rows, obj, cols, colorder, tail = [], [], None, {}, [], []
lo, up, bin_ = {}, {}, set(); sec = None; integ = False
with open(src) as f:
    for line in f:
        if line[:1] not in (' ', '\t') and line.strip():
            sec = line.split()[0]
            if sec not in ('ROWS', 'COLUMNS'): (head if not rows and not cols else tail).append(line)
            continue
        if not line.strip(): continue
        t = line.split()
        if sec == 'ROWS':
            if t[0] == 'N' and obj is None: obj = (t[0], t[1])
            else: rows.append((t[0], t[1]))
        elif sec == 'COLUMNS':
            if "'MARKER'" in line: integ = "'INTORG'" in line; continue
            c = t[0]
            if c not in cols: cols[c] = [integ, []]; colorder.append(c)
            for i in range(1, len(t) - 1, 2): cols[c][1].append((t[i], t[i + 1]))
        elif sec is not None:
            (head if not rows and not cols else tail).append(line)
            if sec == 'BOUNDS':
                ty, c = t[0], t[2]; v = float(t[3]) if len(t) > 3 else 0.0
                if ty in ('UP', 'UI'): up[c] = v
                elif ty in ('LO', 'LI'): lo[c] = v
                elif ty == 'FX': lo[c] = up[c] = v
                elif ty == 'FR': lo[c], up[c] = -math.inf, math.inf
                elif ty == 'MI': lo[c] = -math.inf
                elif ty == 'BV': lo[c], up[c] = 0.0, 1.0; bin_.add(c)
lg = lambda d: round(math.log2(d)) if d else -1
rv = {r: [] for _, r in rows}
def ckind(c):
    it, ent = cols[c]; l = lo.get(c, 0.0); u = up.get(c, 1.0 if it else math.inf)
    b = 'fix' if l == u else '01' if (l, u) == (0, 1) else ('0' if l == 0 else '-' if l == -math.inf else 'l') + ('+' if u == math.inf else 'u')
    o = 0.0; d = 0
    for r, v in ent:
        if r == obj[1]: o = float(v)
        elif r in rv: rv[r].append(float(v)); d += 1
    return (it or c in bin_, b, lg(d), (o > 0) - (o < 0))
ck = {c: ckind(c) for c in colorder}
def rkind(ty, r):
    v = rv[r]; a = {abs(x) for x in v}
    s = 'n' if not v else ('1' if a == {1.0} else 'e' if len(a) == 1 else 'g') + ('s' if len({x > 0 for x in v}) == 1 else 'm')
    return (ty, lg(len(v)), s)
rk = {r: rkind(ty, r) for ty, r in rows}
def slots(items, kind, rng):
    g = {}
    for x in items: g.setdefault(kind(x), []).append(x)
    for v in g.values(): rng.shuffle(v)
    it = {k: iter(v) for k, v in g.items()}
    return [next(it[kind(x)]) for x in items]
def blocks(items, kind, rng):
    g = {}
    for x in items: g.setdefault(kind(x), []).append(x)
    ks = list(g); rng.shuffle(ks)
    return [x for k in ks for x in g[k]]
def write(dst, rows_, order):
    rank = {obj[1]: -1}
    for k, (_, r) in enumerate(rows_): rank[r] = k
    with open(dst + '.part', 'w') as g:
        g.writelines(head); g.write(f'ROWS\n {obj[0]}  {obj[1]}\n')
        g.writelines(f' {ty}  {r}\n' for ty, r in rows_); g.write('COLUMNS\n'); m = 0
        for c in order:
            it, ent = cols[c]
            if it: g.write(f"    M{m}  'MARKER'  'INTORG'\n")
            for r, v in sorted(ent, key=lambda e: rank[e[0]]): g.write(f'    {c}  {r}  {v}\n')
            if it: g.write(f"    M{m}  'MARKER'  'INTEND'\n"); m += 1
        g.writelines(tail)
    os.rename(dst + '.part', dst)
krow = lambda x: rk[x[1]]; kcol = ck.get
for s in seeds:
    rng = random.Random(f"{s}:{os.path.basename(src)}")
    R = rows[:]; rng.shuffle(R); C = colorder[:]; rng.shuffle(C)
    write(f'{pre}__a{s}.mps', R, colorder); write(f'{pre}__b{s}.mps', rows, C); write(f'{pre}__e{s}.mps', R, C)
    rng = random.Random(f"c{s}:{os.path.basename(src)}"); write(f'{pre}__c{s}.mps', slots(rows, krow, rng), slots(colorder, kcol, rng))
    rng = random.Random(f"d{s}:{os.path.basename(src)}"); write(f'{pre}__d{s}.mps', blocks(rows, krow, rng), blocks(colorder, kcol, rng))
runs = lambda ks: sum(1 for i, k in enumerate(ks) if i == 0 or k != ks[i - 1])
print(json.dumps({"problem": os.path.basename(pre), "rows": len(rows), "cols": len(colorder), "row_kinds": len(set(rk.values())), "col_kinds": len(set(ck.values())),
                  "row_runs": runs([rk[r] for _, r in rows]), "col_runs": runs([ck[c] for c in colorder])}))
