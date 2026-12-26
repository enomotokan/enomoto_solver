"""机上: 1T の番のログ (木の手間・木の残りの重み付き) に、Φ = (暫定解 − 下界) × 残りの重み の減りで比べる規則を当てる。
番ごとに、木の側 = 重みの減り + 木の上げた下界、DW の側 = DW の上げた下界 を、その時の Φ に対する割合の対数で数え、始めからの累計 ÷ 手間を比べる。
python3 phidesk.py ログ.gz …"""
import gzip, math, re, sys
F = re.compile(r'DWBOUND turn (\d+): work (\S+) \(sum (\S+), \S+\), tree work (\S+) weight (\S+), bound (\S+) -> (\S+), own (\S+), limit (\S+), zero (\S+), next weight ([^,]+),.*\(([\d.]+)s\)$')
def load(f):
    R = []
    for l in gzip.open(f, 'rt'):
        m = F.search(l.strip())
        if m:
            g = m.groups(); R.append([int(g[0])] + [float(x) for x in g[1:8]] + [float(g[8]), g[9] == 'true', float(g[10]), float(g[11])])
    return R
if __name__ == '__main__':
    for f in sys.argv[1:]:
        R = load(f); print('##', f.split('/')[-1], len(R))
        w0 = 1.0; lb = None; gt = gd = tt = td = 0.0; k = max(1, len(R) // 22)
        for i, (n, u, s, tw, w, b0, b1, own, lim, zero, nw, sec) in enumerate(R):
            G = lambda b: max(lim - b, 0) if not zero else 1.0
            a = 0.0
            if w > 0 and w0 > w: a += math.log(w0 / w)
            if lb is not None and G(b0) > 0 and G(lb) > G(b0): a += math.log(G(lb) / G(b0))
            d = math.log(G(b0) / G(b1)) if G(b1) > 0 and G(b0) > G(b1) else (math.inf if G(b1) == 0 < G(b0) else 0.0)
            gt += a; gd += d; tt += tw; td += u; w0 = w; lb = b1
            if i % k == 0 or i == len(R) - 1:
                rt, rd = gt / tt, gd / td
                print(f'{n:4d} {sec:7.1f}s tree {tt:7.1f} dw {td:7.1f} w {w:.4f} lb {b1:.7g} lim {lim:.7g} | ln: tree {gt:.3f} dw {gd:.3f} | rate t {rt:.4f} d {rd:.4f} share {rd/(rd+rt) if rd+rt>0 and rd<math.inf else -1:.2f} nw {nw:g}')
