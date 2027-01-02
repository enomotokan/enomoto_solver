"""切の走で捨てた「閉じた」印を、ENOMOTO_MIP_KNOWEND の条件 (knowscope::end_within) に当てる: python3 would.py 組 [組 ...]。
捨てる時点までは切・入の動きが同じなので、通る印なら入はその時点で終わる (格子の印は `l` の側なので、ここでは幅だけ出す)。t は全体の時計"""
import gzip,json,sys
from pathlib import Path
D=Path(__file__).resolve().parent
for k in sys.argv[1:]:
    R={(r['p'],r['arm'],r['seed']):r['result'] for r in map(json.loads,open(D/f'{k}.jsonl'))}
    for (p,a,s),r in sorted(R.items()):
        if not a.startswith('off'): continue
        for l in gzip.open(next((D/'logs').glob(f'{k}_{p}_{a}_t*_s{s}.log.gz')),'rt'):
            if not l.startswith('KNOWCLOSE closed: '): continue
            d=json.loads(l[18:].replace('NaN','null').replace('inf','null'))
            if d['kept'] or d['inc'] is None: continue
            z=d['inc']; m=max(1,abs(z)); ok=z-d['u']<=max(d['rel_gap']*m,d['abs_gap'])+1e-9*m
            print(k,p,a,'種',s,'捨てた時 %.1f'%d['t'],'終わり %.1f %s'%(r['time'],r['status']),'t で受け取れる' if ok else 't では受け取れない','格子' if d['lat'] else '','帯/|z| %.1e'%((d['lim']-d['u'])/m))
