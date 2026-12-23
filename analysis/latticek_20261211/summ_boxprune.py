"""diag_boxprune.py の出力を集計する (boxprune.md の 2 節)。使い方: python3 summ_boxprune.py 出力"""
import re, sys
L = open(sys.argv[1]).read().splitlines()
cur = None; rows = []
for l in L:
    if l.startswith('seed'):
        cur = {'seed': int(l.split()[1])}; rows.append(cur)
    elif 'DIAG_LATBOX' in l and cur is not None:
        m = re.search(r'level k (\d+) (.+?), rhs tried (\d+), nodes (\d+) \(cost (\d+)\), prunable subtrees (\d+), nodes in them (\d+) \(cost (\d+)\), leaves (\d+) \(box fail (\d+), in pruned subtrees (\d+)\), solutions in pruned subtrees (\d+), check columns (\d+) \(ni (\d+)\), leaf y error (\S+)', l)
        g = m.groups()
        cur.update(k=int(g[0]), res=g[1], rhs=int(g[2]), nodes=int(g[3]), cost=int(g[4]), prs=int(g[5]), pn=int(g[6]), pc=int(g[7]), leaves=int(g[8]), bf=int(g[9]),
                   lp=int(g[10]), bad=int(g[11]), ni=int(g[13]), err=float(g[14]))
    elif 'HNFPRE_LAT_K:' in l and 'ticks' in l and cur is not None:
        m = re.search(r'ticks ([0-9.e+]+)/([0-9.e+]+)', l); cur['used'] = float(m[1]); cur['cap'] = float(m[2])
have = [r for r in rows if 'res' in r]
for res in ('optimal', 'infeasible', 'gave up'):
    rs = [r for r in have if r['res'] == res]
    if not rs:
        continue
    c, pc = sum(r['cost'] for r in rs), sum(r['pc'] for r in rs)
    print(f"{res}: {len(rs)} 問、列挙の手間の合計 {c:.3e} のうち刈れる部分木の中 {pc / max(c, 1):.3f}、右辺の数の中央値 {sorted(r['rhs'] for r in rs)[len(rs) // 2]}、"
          f"ノード / 右辺の中央値 {sorted(r['nodes'] / max(r['rhs'], 1) for r in rs)[len(rs) // 2]:.1f}、葉 {sum(r['leaves'] for r in rs)} (箱落ち {sum(r['bf'] for r in rs)})")
print('誤りの印 (刈れる部分木の中の解)', sum(r['bad'] for r in have), ' 葉の y の差の最大 %.2e' % max(r['err'] for r in have))
print('--- 諦め (問題ごと)')
for r in [r for r in have if r['res'] == 'gave up']:
    ndiag = r['nodes']
    print(f"seed {r['seed']}: k {r['k']}, 右辺 {r['rhs']}, ノード {ndiag}, ノード / 右辺 {ndiag / max(r['rhs'], 1):.1f}, 刈れる (手間) {r['pc'] / max(r['cost'], 1):.2f}, "
          f"葉 {r['leaves']} (箱落ち {r['bf']}), 列 {r['ni']}, 手間 {r.get('used', 0):.2e} / {r.get('cap', 0):.2e}")
