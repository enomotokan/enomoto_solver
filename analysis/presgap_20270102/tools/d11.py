"""doon の切り分け (HEAD5 の追加、HiGHS の前処理の後 doon_h から): t を残す形と消す形。work の場所で動かす。
i: 枠ごとの 1 本化だけ / r: 元の大 M を残してしきい値の行 (つり合いの形 ΣY ≤ ΣX) を足すだけ / rc: 同じくクリークの形 (ΣY + Σ(N∖X) ≤ 1) /
ha: i + しきい値の行 (元の大 M は全部外れ、t は 1 本化の 2 行が縛るので戻さなくて済む) / ni: t も消す (= doon_t)"""
from lib import *; import pickle
L=lambda f: pickle.load(open(f,'rb'))
m=L('doon_h.pkl'); i=L('doon_sum.pkl')[0]; t=L('doon_t.pkl')[0]; c=L('doon_clq.pkl')
def rows(q): A=q['A'].tocsr(); k=np.array([r.startswith('T') and r not in S for r in q['rn']]); return A[k],q['rl'][k],q['ru'][k]
S=set(m['rn'])
def add(q,x):
    A,l,u=rows(x); p=dict(q); p['A']=sp.vstack([q['A'].tocsr(),A]).tocsc(); p['rl']=np.r_[q['rl'],l]; p['ru']=np.r_[q['ru'],u]; p['rn']=[f'R{j}' for j in range(p['A'].shape[0])]; return p
for nm,q in dict(i=i,r=add(m,t),rc=add(m,c),ha=add(i,t),ni=t).items():
    print(nm,stat(q),'LP',lp(q)[:2],flush=True); write(q,f'doon_{nm}.mps')
