# 木の遅さの内訳: 時刻つきの経過の行から、木の間の (LP の行の平均、1 ノードあたりの node_iters、1 反復あたりの秒) を既定と形 1 で比べる
# 使い方: python3 nodespeed.py <ログの置き場>...
import glob, gzip, os, re, sys
P = re.compile(r'^MIP: +([\d.]+)s nodes +(\d+) .*?node_iters (\d+).*?lp_rows (\d+)')
def rd(f):
    v = [tuple(map(float, m.groups())) for l in gzip.open(f, 'rt', errors='replace') if (m := P.search(l))]
    # 木の再スタートでノード数が戻る所は区切って足す
    n = it = t = rs = w = 0
    for a, b in zip(v, v[1:]):
        if b[1] > a[1] and b[2] >= a[2]:
            n += b[1] - a[1]; it += b[2] - a[2]; t += b[0] - a[0]; rs += (b[1] - a[1]) * b[3]; w += b[1] - a[1]
    return n, it / max(n, 1), t / max(it, 1), rs / max(w, 1)
print('| 問題 | ノード 既定 → 形1 | 行の平均の比 | 反復/ノードの比 | 秒/反復の比 |\n|---|---|---|---|---|')
for d in sys.argv[1:]:
    for f in sorted(glob.glob(os.path.join(d, 'alt1_*_s1_t1.log.gz'))):
        g = f.replace('alt1_', 'def_'); p = os.path.basename(f)[5:-len('_s1_t1.log.gz')]
        if not os.path.exists(g) or re.match(r'r\d_', p): continue
        a, b = rd(g), rd(f)
        if a[0] < 1000 or b[0] < 100: continue
        q = lambda i: f'{b[i]/a[i]:.2f}' if a[i] else '-'
        print(f'| {p} | {a[0]:.0f} → {b[0]:.0f} | {q(3)} | {q(1)} | {q(2)} |')
