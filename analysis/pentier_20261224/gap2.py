"""比の 2 つの取り方: A = 罰金の段どうし、B = 目的の全部の |費用| の中での隣 (罰金の段 k の下の、罰金以外も含む次に小さい費用)。"""
import json,sys
from pathlib import Path
import numpy as np, highspy
D=Path("/home/user/enomoto_solver/analysis/pentier_20261224"); P=sys.argv[1:]; sys.argv[1:]=["1"]
sys.path.insert(0,str(D.parent/"gapnow_20261223/vbcount")); import vbcount as V
if not P: P=[json.loads(l)["problem"] for l in open(D/"diag_pay.jsonl")]
def get(p):
    m,_=V.fetch(p); h=highspy.Highs(); h.setOptionValue("output_flag",False); h.readModel(str(m)); L=h.getLp(); n=L.num_col_; g=-1. if "Max" in str(L.sense_) else 1.
    c=g*np.array(L.col_cost_); lo,up,rl,ru=(np.array(x) for x in(L.col_lower_,L.col_upper_,L.row_lower_,L.row_upper_)); A=L.a_matrix_; s,I,W=np.array(A.start_),np.array(A.index_),np.array(A.value_); C=np.repeat(np.arange(n),np.diff(s))
    E=(rl==ru)[I]; b=lambda q:np.bincount(C[q],minlength=n); hurt=~E&np.where(W>0,np.isfinite(ru[I]),np.isfinite(rl[I])); rel=~E&~hurt
    q=(c>0)&np.isfinite(lo)&(lo<up)&(b(hurt)==0)&(b(E)<=1)&(b(rel)+b(E)>0); u=np.unique(c[q])[::-1]
    a=np.unique(np.abs(c[(c!=0)&(lo<up)])); rA=max(list(u[:-1]/u[1:])+[1.0]); B=[(v/a[a<v*(1-1e-9)].max(),v) for v in u if (a<v*(1-1e-9)).any()]; rB=max(B+[(1.0,0)])
    return q.sum(),len(u),rA,rB[0],rB[1],len(a)
if __name__=="__main__":
    for p in P:
        r=get(p); print(f"{p:26s} 罰金 {r[0]:6d} 段 {r[1]:4d} A {r[2]:9.2f} ({1-1/r[2]:.3f})  B {r[3]:9.2f} ({1-1/r[3]:.3f}) 費用 {r[4]:.4g} 全費用の種類 {r[5]}",flush=True)
