"""IBCARRY の比べ: python3 cmp.py cmp_4t.jsonl (腕 def・ibc、(問題, 種) ごと)"""
import json, math, sys, re
solu = {}
for l in open('../../scripts/miplib2017-v31.solu'):
    t = l.split()
    if len(t) >= 3 and t[0] == '=opt=': solu[t[1]] = float(t[2])
for f in sys.argv[1:]:
    R = {}; add = {}
    for l in open(f):
        r = json.loads(l); R[(r['problem'], r['seed'], r['tag'])] = r
        a = [int(m.group(1)) for k in r['keep'] for m in [re.search(r'IBCARRY: restart \d+: (\d+) implied', k)] if m]
        if a: add[(r['problem'], r['seed'])] = sum(a)
    def ok(r): return r['result']['status'] in ('optimal', 'infeasible')
    def t(r): return r['result']['time'] if ok(r) else r['tl']
    keys = sorted({(p, s) for p, s, _ in R})
    print('==', f)
    for tg in ('def', 'ibc'):
        rs = [R[(p, s, tg)] for p, s in keys]
        bad = [(r['problem'], r['seed']) for r in rs if r['problem'] in solu and r['result']['status'] == 'optimal' and abs(r['result']['objective'] - solu[r['problem']]) > 1e-6 * max(1, abs(solu[r['problem']]))]
        sg = math.exp(sum(math.log(t(r) + 1) for r in rs) / len(rs)) - 1
        print(f"  {tg}: 回 {len(rs)} 解けた {sum(map(ok, rs))} 誤答 {bad} 時間の幾何平均(+1) {sg:.2f}s")
    both = [k for k in keys if ok(R[k + ('def',)]) and ok(R[k + ('ibc',)])]
    ratio = math.exp(sum(math.log((t(R[k + ('ibc',)]) + 1) / (t(R[k + ('def',)]) + 1)) for k in both) / len(both))
    print(f"  両方解けた {len(both)} 回での ibc/def の比 {ratio:.3f}")
    added = [k for k in keys if add.get(k, 0) > 0]
    if added:
        ra = math.exp(sum(math.log((t(R[k + ('ibc',)]) + 1) / (t(R[k + ('def',)]) + 1)) for k in added) / len(added))
        print(f"  足した回 {len(added)} での ibc/def の比 (時間切れは {R[added[0]+('def',)]['tl']}s で数える) {ra:.3f}")
    for k in added:
        a, b = R[k + ('def',)], R[k + ('ibc',)]
        print(f"    {k[0]} 種 {k[1]}: 足した {add[k]}  def {a['result']['status'][:4]} {t(a):.1f}s  ibc {b['result']['status'][:4]} {t(b):.1f}s")
