# ROWSRC の行から、再スタート後の求解で、指定のノード数までに加えた・消した行の数を呼んだ場所ごとに出す
import gzip, re, sys
f = sys.argv[1]; targets = [int(x) for x in sys.argv[2:]]
base = None; out = {}
def parse(ln):
    m = re.match(r'ROWSRC: t ([\d.]+) restarts (\d+) nodes (\d+) lp_rows (\d+) \|(.*)', ln)
    if not m: return None
    d = {}
    for it in m.group(5).split():
        k, v = it.rsplit(':', 1); c, n = v.split('/'); d[k] = (int(c), int(n))
    return float(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4)), d
for ln in gzip.open(f, 'rt', errors='replace'):
    r = parse(ln)
    if not r or r[1] != 1: continue
    if base is None: base = r
    for t in targets:
        if t not in out and r[2] >= t: out[t] = r
print(f, 'base: t %.1f nodes %d rows %d' % (base[0], base[2], base[3]))
for t, r in sorted(out.items()):
    print(f'-- nodes {r[2]} t {r[0]:.1f} lp_rows {r[3]}')
    for k in sorted(set(r[4]) | set(base[4])):
        c = r[4].get(k, (0, 0)); b = base[4].get(k, (0, 0))
        if c[1] - b[1]: print(f'   {k:28s} calls {c[0]-b[0]:6d} rows {c[1]-b[1]:7d}')
