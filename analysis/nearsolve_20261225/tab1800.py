# 1800 秒の解き直し (res1800.jsonl、4T) に、同じ問題の HiGHS の記録 (rel240d_20261209、600 秒) を並べる: python3 tab1800.py
# HiGHS は別の台・別の日・600 秒なので、秒の比には使わない (解けるか・下界がどこまで上がるかの目安)
import json,glob
from pathlib import Path
D=Path(__file__).resolve().parent; H={}
for f in glob.glob(str(D.parent/'rel240d_20261209/res_s*.jsonl')):
    for l in open(f):
        r=json.loads(l)
        if str(r.get('cfg')).startswith('highs_t'): H[r['problem'],r['cfg'][-1]]=r['result']
def bd(q): return next((q[k] for k in ('bound','best_bound','dual_bound') if q.get(k) is not None),None)
def c(q):
    if not q: return 'なし'
    if q.get('status')=='optimal': return f"{q['time']:.0f} 秒で最適"
    o,b=q.get('objective'),bd(q); f=lambda v:'—' if v is None else f'{v:.7g}'
    g='' if o is None or b is None else f'、差 {abs(o-b)/max(abs(o),1e-9)*100:.2g}%'
    return f"{q.get('status')} 解 {f(o)}・下界 {f(b)}{g}"
print('| 問題 | ENOMOTO 4T・1800 秒 | HiGHS 4T・600 秒 | HiGHS 1T・600 秒 |\n|---|---|---|---|')
for l in open(D/'res1800.jsonl'):
    r=json.loads(l); print('|',r['p'],'|',c(r['result']),'|',c(H.get((r['p'],'4'))),'|',c(H.get((r['p'],'1'))),'|')
