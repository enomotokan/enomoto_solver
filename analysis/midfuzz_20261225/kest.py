"""OBJUB の見積もりの手間を問題ごとに集計する: python3 kest.py ログの置き場 結果.jsonl [比べる結果.jsonl...]
k の見積もり (estimate Ns)、c の見積もり (OBJUB c: estimate Ns)、o の見積もり (estimates Ns) の秒と回数、再スタートした数を並べる"""
import json, re, sys
from pathlib import Path
L = Path(sys.argv[1]); R = {json.loads(l)['name']: json.loads(l) for l in open(sys.argv[2])}
O = [{json.loads(l)['name']: json.loads(l) for l in open(f)} for f in sys.argv[3:]]
tot = [0.0, 0.0, 0.0, 0, 0, 0]; rows = []
for n, r in sorted(R.items()):
    t = ''.join(f.read_text(errors='replace') for f in L.glob(f'{n}_*.log'))
    k = sum(map(float, re.findall(r'after the presolve .*\(estimate ([\d.]+)s\)', t)))
    c = list(map(float, re.findall(r'OBJUB c: estimate ([\d.]+)s', t)))
    o = list(map(float, re.findall(r'OBJUB o: from the original .*\(estimates ([\d.]+)s\)', t)))
    rs = len(re.findall(r'OBJUB c: new solution .*; restart|OBJUB: restart \d+:|OBJUB o: solving again', t))
    tot[0] += k; tot[1] += sum(c); tot[2] += sum(o); tot[3] += len(c); tot[4] += len(o); tot[5] += rs > 0
    rows.append((n, r['status'], r['time'], k, sum(c), len(c), sum(o), len(o), rs, [(x[n]['status'], round(x[n]['time'], 1)) for x in O if n in x]))
print('問題 状態 秒 | k見積もり秒 | c見積もり秒(回) | o見積もり秒(回) | 問題を変えた回数 | 比べる結果')
for x in rows:
    if x[1] != 'optimal' or x[8] or x[3] + x[4] + x[6] > 0.5 or any(s != 'optimal' for s, _ in x[9]):
        print(f'{x[0]} {x[1]} {x[2]:.1f} | {x[3]:.2f} | {x[4]:.2f}({x[5]}) | {x[6]:.2f}({x[7]}) | {x[8]} | {x[9]}')
print(f'合計: k {tot[0]:.2f} 秒、c {tot[1]:.2f} 秒 ({tot[3]} 回)、o {tot[2]:.2f} 秒 ({tot[4]} 回)、問題を変えた問題 {tot[5]}/{len(R)}')
