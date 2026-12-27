"""objub P58 の外の 30 問の 1T 種 1、既定 対 kcno (GGo5、2015d111d0) の表。
道筋が同じ (状態・ノード数が同じ) 問題は比 1、違う問題だけの表を分ける。時間切れは 300 秒の時点の解と下界も並べる。
働いたかは記録の「OBJUB: column」「presolving again」「OBJUB c: … ; restart」「solving again from the original problem (」で見る。"""
import gzip, json, math, random, re, sys
from pathlib import Path
random.seed(1)
D = Path(__file__).resolve().parent
LOG = D.parent / 'removeC_20261224' / 'logs'
res = sys.argv[1] if len(sys.argv) > 1 else 'res_kb1_GGo5.jsonl'
pre = sys.argv[2] if len(sys.argv) > 2 else 'kb'
T = sys.argv[3] if len(sys.argv) > 3 else '1T'
seed = int(sys.argv[4]) if len(sys.argv) > 4 else 1
R = {}
for l in open(D / res):
    r = json.loads(l)
    if r['seed'] == seed: R[(r['tag'], r['problem'])] = r
ps = []
for (t, p) in R:
    if p not in ps: ps.append(p)
def worked(p):
    f = LOG / f'{pre}kcno_{T}_{p}_s{seed}.log.gz'
    if not f.exists(): return None
    t = gzip.open(f, 'rt', errors='replace').read()
    return dict(col=len(re.findall(r'OBJUB: column', t)), pre=len(re.findall(r'presolving again', t)),
                c=len(re.findall(r'OBJUB c: new solution.*; restart\n', t)), o=len(re.findall(r'solving again from the original problem \(', t)))
def ratio(x):
    gm = math.exp(sum(map(math.log, x)) / len(x))
    bs = sorted(math.exp(sum(math.log(random.choice(x)) for _ in x) / len(x)) for _ in range(2000))
    return '%d 問 %.3f [%.3f, %.3f]' % (len(x), gm, bs[50], bs[1949])
def fmt(r):
    s = r['result']
    if s['status'] == 'optimal': return '解けた %6.1f 秒 目的 %.6g' % (s['time'], s['objective'])
    return '%s 300 秒 解 %s 下界 %s' % (s['status'], '%.6g' % s['objective'] if s.get('objective') is not None else '-', '%.6g' % s['bound'] if s.get('bound') is not None else '-')
same, diff, allr = [], [], []
for p in ps:
    d, k = R[(f'{pre}def_{T}', p)], R[(f'{pre}kcno_{T}', p)]
    dr, kr = d['result'], k['result']
    x = (kr['time'] + 1) / (dr['time'] + 1)
    sm = dr['status'] == kr['status'] and dr.get('nodes') == kr.get('nodes')
    (same if sm else diff).append((p, d, k, x)); allr.append(1.0 if sm else x)
print(f'{T} 種 {seed}、{len(ps)} 問。道筋が同じ {len(same)} 問 (比 1)、違う {len(diff)} 問')
print('全体 (道筋が同じは 1):', ratio(allr))
print('全体 (素の秒):', ratio([x for *_, x in same + diff]))
if diff: print('道筋が違う問題だけ:', ratio([x for *_, x in diff]))
sol = [sum(R[(f'{pre}{a}_{T}', p)]['result']['status'] == 'optimal' for p in ps) for a in ['def', 'kcno']]
print('解けた数 既定 %d、kcno %d' % tuple(sol))
mm = [p for p, d, k, _ in same + diff if d['result']['status'] == 'optimal' == k['result']['status'] and abs(d['result']['objective'] - k['result']['objective']) > 1e-6 * max(1, abs(d['result']['objective']))]
print('目的値の食い違い', mm)
print()
print('道筋が違う問題 (既定 / kcno、ノード数、最大メモリ MB、kcno の働き col/pre/c/o)')
for p, d, k, x in sorted(diff, key=lambda t: -t[3]):
    w = worked(p)
    print('  %-24s 比 %.2f | 既定 %s ノード %s %d MB | kcno %s ノード %s %d MB | %s' % (p, x, fmt(d), d['result'].get('nodes'), (d['rss_kb'] or 0) // 1024, fmt(k), k['result'].get('nodes'), (k['rss_kb'] or 0) // 1024, w and '%d/%d/%d/%d' % (w['col'], w['pre'], w['c'], w['o'])))
print()
print('道筋が同じ問題')
for p, d, k, x in same:
    w = worked(p)
    print('  %-24s 素の比 %.2f | %s | %s | %s' % (p, x, fmt(d), fmt(k), w and '%d/%d/%d/%d' % (w['col'], w['pre'], w['c'], w['o'])))
