"""wclass.py と wrep.py の結果から、種ごとの判定の表を作る: python3 wsum.py wclass.jsonl wrep.jsonl
正しい値は、wclass の全部の点 (HiGHS 2 通り・当方 2 通り) の整数の組を固定して緩め 0 で解いた LP の値の最小 (厳密に実行可能な点のうち一番良いもの)。
1 走ごとに: 正 (相対 1e-6 で合う) / 誤 (最適と答えて悪い) / 境 (最適と答えて良い = 許容の内の点) / 不 (実行不能と答えた) / 結 (結論なし) / 時 (時間切れ)。
厳密に実行可能な点が 1 つもなければ HiGHS の主張した値の最小を使い、種に「緩」と付ける"""
import json, sys, collections
C = {json.loads(l)['seed']: json.loads(l) for l in open(sys.argv[1])}
R = collections.defaultdict(list)
for l in open(sys.argv[2]): r = json.loads(l); R[r['seed']].append(r)
def ref(c):
    v = [p['0'] for k, p in c.items() if isinstance(p, dict) and p.get('0') is not None]
    if v: return min(v), ''
    h = [p['claimed'] for k, p in c.items() if k.startswith('highs') and isinstance(p, dict) and isinstance(p.get('claimed'), float)]
    return (min(h), '緩') if h else (None, '')
def mark(r, z):
    st, ob = r['status'], r['obj']
    if st == 'optimal':
        if z is None: return '?'
        d = ob - z; t = 1e-6 * (1 + abs(z))
        return '正' if abs(d) <= t else ('誤' if d > 0 else '境')
    return {'infeasible': '不', 'not_solved': '結', 'time_limit': '時'}.get(st, st[:1])
rows = []; cnt = collections.Counter()
for s in sorted(R):
    z, f = ref(C.get(s, {}))
    m1 = ''.join(mark(r, z) for r in sorted(R[s], key=lambda r: r['mipseed']) if r['th'] == 1)
    m4 = ''.join(mark(r, z) for r in sorted(R[s], key=lambda r: r['mipseed']) if r['th'] == 4)
    a = m1 + m4
    cl = '誤答' if ('誤' in a or '不' in a) else ('結論なし' if '結' in a else ('時間切れ' if '時' in a else ('正答' if set(a) <= {'正'} else '境目')))
    cnt[cl] += 1; rows.append((s, f, z, m1, m4, cl))
print('| 種 | 正しい値 | 1T (種 0〜2) | 4T (種 0〜2) | 分類 |\n|---|---|---|---|---|')
for s, f, z, m1, m4, cl in rows: print(f'| {s} | {"—" if z is None else "%.6f" % z}{" (緩)" if f else ""} | {m1} | {m4} | {cl} |')
print('\n記号: 正 = 正しい値、誤 = 最適と答えて悪い、境 = 最適と答えて良い (許容の内の点)、不 = 実行不能と答えた、結 = 結論なし、時 = 時間切れ。')
print('分類 (誤・不が 1 つでもあれば誤答、次に結、時の順): ' + '、'.join(f'{k} {v}' for k, v in cnt.items()))
