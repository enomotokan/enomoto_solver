"""python3 zagg.py <perf script の出力の置き場>: 確保・ゼロ埋めの標本を、直接の呼び手 (LP・LU の側か) で分ける"""
import re, sys, collections
for p in ('pk1', 'roll3000', 'mc11'):
    N = 0; C = collections.Counter(); Z = collections.Counter()
    for b in open(f'{sys.argv[1]}/d_{p}.txt').read().split('\n\n'):
        f = [x[1].strip() for x in (l.split(None, 1) for l in b.split('\n')) if len(x) == 2]
        if not f: continue
        N += 1
        if not re.match(r'_?mi_|__memset|clear_page|exc_page', f[0]): continue
        r = next((x for x in f if x.startswith('_R') and 'RawVec' not in x), '')
        g = 'simplex' if '7simplex2lu' in r or '7simplex20slope' in r or '7simplex12basis' in r or '7simplex6mip_lpNt' in r else ('不明' if not r else 'ほか')
        C[g] += 1
        if re.match(r'_mi_page_malloc_zero|__memset|clear_page', f[0]): Z[g] += 1
    pc = lambda c: {k: f'{100*v/N:.2f}%' for k, v in c.most_common()}
    print(p, N, '確保・解放・ゼロ埋め', pc(C), 'うちゼロ埋め', pc(Z))
