"""lp_fuzz_wide mip の種を解き、正しい値と比べる。使い方: PYTHONPATH=版 rseed.py スレッド 回数 [種…]
正: 相対 1e-6 以内、境目: 1e-5 以内 (許容の内で割れる)、誤: それ以外の最適と「実行不能」、結論なし・時間切れは状態のまま。正しい値が 0 の種は HiGHS の値を使う"""
import sys,os
from collections import Counter
sys.path.insert(0,"/home/user/es_mg/scripts")
os.environ["ENOMOTO_MIP_THREADS"]=sys.argv[1]
import lp_fuzz_wide as W
rep=int(sys.argv[2])
for l in open(os.path.dirname(os.path.abspath(__file__))+"/seeds.txt"):
    s,z=l.split(); z=float(z)
    if sys.argv[3:] and s not in sys.argv[3:]: continue
    p=W.gen(int(s),True)
    if z==0:
        h=[v if isinstance(v,float) else v[0] for v in (W.highs(p,False),W.highs(p,True)) if v is not None]
        z=min(h) if h else None
    c=Counter()
    for k in range(rep):
        st,o,x=W.ours(p)
        if st=="optimal" and z is None: v=W.viol(p,x,1e-6); c["参照なし "+(f"{o:.4f}" if v is not None else "許容外 "+f"{o:.4f}")]+=1
        elif st=="optimal":
            e=abs(o-z)/max(1,abs(z)); c["正" if e<=1e-6 else ("境目 " if e<=1e-5 else "誤 ")+f"{o:.4f}"]+=1
        else: c["誤 実行不能" if st=="infeasible" else st]+=1
    print("RS",s,sys.argv[1]+"T",dict(c),flush=True)
