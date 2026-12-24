"""根の LP の前後の表 (既定 / CRASH=1): python3 roottab.py ログの置き場。ログは run_ab.py の *_<問題>_s<種>_ours.log.gz。
k = 当てはまる列の数、手間は「root LP work」の tick-s、前 = 根の LP が始まるまでの秒。各ログの最初の主の根だけを見る。"""
import glob, gzip, re, sys, os
R = {}
for f in glob.glob(sys.argv[1] + '/*_ours.log.gz'):
    m = re.match(r'(def|crash)_\w+?t(\d)_(.+)_s(\d+)(?:_t\d)?_ours', os.path.basename(f))
    if not m: continue
    s = gzip.open(f, 'rt', errors='replace').read()
    g = lambda p: next(iter(re.findall(p, s)), None)
    R[m[3], int(m[2]), int(m[4]), m[1]] = dict(k=g(r'ROOTLP_CRASH: (\d+)'), sz=g(r'root LP size: rows (\d+), free columns (\d+), nonzeros (\d+)'),
        w=g(r'root LP work: ([\d.]+) tick-s \((\d+) iters, ([\d.]+)s'), pre=g(r'solving the root LP \(([\d.]+)s'))
print('| 問題 | T | 種 | 行 m | 非零 | k | 前 (秒) | 既定 反復・手間・秒 | CRASH 反復・手間・秒 | 既定の反復/m | 手間/前 |\n|' + '---|' * 11)
for p, t, s, a in sorted(R):
    if a != 'crash' or (p, t, s, 'def') not in R: continue
    d, c = R[p, t, s, 'def'], R[p, t, s, 'crash']; z = d['sz'] or c['sz'] or ('0',) * 3
    f = lambda r: '・'.join((r['w'][1], r['w'][0], r['w'][2])) if r['w'] else '終わらず'
    it = f"{int(d['w'][1]) / max(1, int(z[0])):.2f}" if d['w'] else '-'; q = f"{float(d['w'][0]) / max(1e-2, float(d['pre'] or 0)):.2f}" if d['w'] else '-'
    print(f"| {p} | {t} | {s} | {z[0]} | {z[2]} | {c['k']} | {d['pre']} | {f(d)} | {f(c)} | {it} | {q} |")
