"""広さの計測 (res.jsonl・logs/) の集計。python3 sum.py [詳しく]。列の割合は外側の求解の段ごとの `MIP: SHRINK`、行は `MIP: SHRINKROW`。
f0 = 前処理の終わりに固定済みの列の割合 (最初の求解)。late = 最後の段の始まりに自由だった列のうち、求解の終わり (時間切れなら 300 秒) までに固定された割合。
gone = 求解の終わりに消えるはずの行の割合 (固定だけ・冗長・1 列だけ)、nz = 固定列を除いた後に残る非零の割合。"""
import json, gzip, re, sys, collections, statistics as st
R = [json.loads(l) for l in open('res.jsonl')]; T = []
for r in R:
    t = gzip.open(f"logs/{r['problem']}.log.gz").read().decode('utf8', 'replace'); d = dict(p=r['problem'], st=r['result']['status'], rss=r['rss'], nodes=r['result'].get('nodes'), time=r['result'].get('time'))
    S = [(m[1], int(m[2]), int(m[3]), int(m[4])) for m in re.finditer(r'MIP: SHRINK (presolve end|root LP end|solve end): restart (\d+),.*?free columns (\d+) of (\d+)', t)]
    W = [(m[1], int(m[2]), *map(int, m.groups()[2:])) for m in re.finditer(r'MIP: SHRINKROW (presolve end|root LP end|solve end): restart (\d+),.*?rows (\d+), fixed (\d+), redundant (\d+), single (\d+), nnz (\d+) free (\d+) left (\d+)', t)]
    if S:
        # 成分・部分問題の行も同じ形で出るので、列のいちばん多い最初の求解と、その再スタートの列 (列の数は除去で減りうる) を見る
        N = max(s[3] for s in S if s[1] == 0); i0 = next(i for i, s in enumerate(S) if s[1] == 0 and s[3] == N)
        d['n'] = N; d['f0'] = 1 - S[i0][2] / max(1, N); d['nr'] = len(re.findall(r'MIP: restart \d+ \(', t))
        e = [i for i, s in enumerate(S) if s[0] == 'solve end' and i > i0 and (s[1] > 0 or s[3] == N)]
        if e:
            k = max(S[i][1] for i in e); i = max((i for i in e if S[i][1] == k), key=lambda i: S[i][3]); e = S[i]
            b = next((s for s in S[i0:i] if s[1] == k and s[3] == e[3]), None); d['k'] = k; d['f1'] = 1 - e[2] / max(1, e[3])
            d['late'] = 1 - e[2] / b[2] if b and b[2] else 0.0
            d['fs'] = 1 - b[2] / max(1, b[3]) if b else d['f0']  # 最後の段の始まりに、まだ残している固定済みの列
            x = W[i]; assert x[0] == e[0] and x[1] == k
            d['rows'] = x[2]; d['gone'] = (x[3] + x[4] + x[5]) / max(1, x[2]); d['nz'] = x[8] / max(1, x[6])
    q = re.findall(r'ROOTRESTART2 (end|cut round|heur resume check): next stage ([0-9.]+)s x shrink ([0-9.]+) vs restart cost ([0-9.]+)s \((\w+)\).*?restart (true|false)', t)
    d['q'] = q; d['drop'] = collections.Counter(re.findall(r'RESTART_DROP_FIXED: (not used \([^)]*\)|columns)', t)); T.append(d)
A = [d for d in T if 'f0' in d]; E = [d for d in A if 'f1' in d]; TL = [d for d in E if d['st'] == 'time_limit']
print('全', len(T), '段の行あり', len(A), '終わりあり', len(E), 'うち時間切れ', len(TL), '段の行なし', [d['p'] for d in T if 'f0' not in d][:40])
h = lambda v: ' '.join(f'>={int(x*100)}%:{sum(y >= x for y in v)}' for x in (.1, .25, .5, .75, .9))
print('前処理の終わりの固定', h([d['f0'] for d in A]), '中央', round(st.median(d['f0'] for d in A), 3))
for nm, X in (('時間切れ', TL), ('それ以外', [d for d in E if d not in TL])):
    print(nm, len(X)); print('  終わりの固定 (前処理の分も含む)', h([d['f1'] for d in X])); print('  前処理の後に固定 (late)', h([d['late'] for d in X])); print('  消えるはずの行', h([d.get('gone', 0) for d in X])); print('  消える非零', h([1 - d.get('nz', 1) for d in X]))
print('\n時間切れで late か gone が 25% 以上'); print('問題 | n | 前処理の固定 | 終わりの固定 | late | 行 | 消える行 | 残る非零 | 再スタート | 除去 | RSS | ノード')
for d in sorted(TL, key=lambda d: -max(d['late'], d.get('gone', 0))):
    if max(d['late'], d.get('gone', 0)) >= .25: print(d['p'], d['n'], f"{d['f0']:.2f} {d['f1']:.2f} {d['late']:.2f}", d.get('rows'), f"{d.get('gone', 0):.2f} {d.get('nz', 1):.2f}", d['nr'], dict(d['drop']), d['rss'], d['nodes'], d['q'][-1:] )
print('\n時間切れで前処理の固定が 50% 以上'); 
for d in sorted(TL, key=lambda d: -d['f0'] * d['n']):
    if d['f0'] >= .5: print(d['p'], d['n'], f"{d['f0']:.2f}", 'late', f"{d['late']:.2f}", 'RSS', d['rss'], 'ノード', d['nodes'])
print('\n再スタートで固定が増えて残っている (最後の段の始まりの固定 fs - f0 >= 10%)')
for d in sorted(E, key=lambda d: d['f0'] - d['fs']):
    if d['k'] > 0 and d['fs'] - d['f0'] >= .1: print(d['p'], d['st'], d['n'], f"f0 {d['f0']:.2f} fs {d['fs']:.2f} f1 {d['f1']:.2f} 残る非零 {d['nz']:.2f}", 'k', d['k'], dict(d['drop']), 'RSS', d['rss'], '秒', round(d['time']))
print('\n再スタートの見積もり (最後の判断)'); L = [(d, d['q'][-1]) for d in A if d['q']]; print('判断あり', len(L), 'する', sum(q[5] == 'true' for _, q in L), 'しない', sum(q[5] == 'false' for _, q in L))
print('  しない: 縮み < 0.1', sum(q[5] == 'false' and float(q[2]) < .1 for _, q in L), '縮み >= 0.1', [(d['p'], *q[1:4]) for d, q in L if q[5] == 'false' and float(q[2]) >= .1])
print('\n除去の見送り', sum((d['drop'] for d in T), collections.Counter()), '再スタートあり', sum(d.get('nr', 0) > 0 for d in A), '回', sum(d.get('nr', 0) for d in A))
json.dump(T, open('sum.json', 'w'))
