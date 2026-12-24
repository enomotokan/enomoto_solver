"""同じ連続列の対 (s_i, s_j) に掛かる 2 つの幅つきの行 (+-M y1, +-M y2) を足すと y1 + y2 = 1 になる対を見つけ、y2 = 1 - y1 を問題の側で代入する。
python3 sub.py <元の.mps> <出力の.mps>"""
import sys, math, highspy
from collections import defaultdict
h=highspy.Highs(); h.setOptionValue("output_flag",False); h.readModel(sys.argv[1]); lp=h.getLp(); A=lp.a_matrix_; n=lp.num_col_; m=lp.num_row_
R=[{} for _ in range(m)]
for j in range(n):
    for k in range(A.start_[j],A.start_[j+1]): R[A.index_[k]][j]=A.value_[k]
I=[int(x)==1 for x in lp.integrality_]; G=defaultdict(dict)   # 対 -> {0-1 列: (係数, 下, 上)} (s_a の係数を +1 にそろえる)
for i in range(m):
    c=sorted(j for j in R[i] if not I[j]); b=[j for j in R[i] if I[j]]
    if len(c)==2 and len(b)==1 and R[i][c[0]]==-R[i][c[1]]:
        t=1/R[i][c[0]]; lo,hi=lp.row_lower_[i]*t,lp.row_upper_[i]*t
        if t<0: lo,hi=hi,lo
        k=(b[0],R[i][b[0]]*t); o=G[tuple(c)].get(k,(-math.inf,math.inf)); G[tuple(c)][k]=(max(o[0],lo),min(o[1],hi))
sub={}
for c,d in G.items():
    if len(d)!=2: continue
    (k1,b1),(k2,b2)=d.items(); (y1,a1),(y2,a2)=k1,k2
    if a1*a2>0: continue
    # a1 y1 - a2 y2 = (行1) - (行2) は [b1lo-b2hi, b1hi-b2lo]。M=a1=-a2 なら M (y1+y2)
    if a1!=-a2: continue
    lo,hi=(b1[0]-b2[1])/a1,(b1[1]-b2[0])/a1
    if a1<0: lo,hi=hi,lo
    ok=[(u,v) for u in (0,1) for v in (0,1) if lo-1e-9<=u+v<=hi+1e-9]
    if ok==[(0,1),(1,0)] and lp.col_cost_[y2]==0: sub[y2]=y1
print("対",len(G),"代入",len(sub))
for i in range(m):
    for y2 in [j for j in R[i] if j in sub]:
        a=R[i][y2]; lo,hi=lp.row_lower_[i]-a,lp.row_upper_[i]-a
        h.changeCoeff(i,y2,0.0); h.changeCoeff(i,sub[y2],-a+R[i].get(sub[y2],0.0)); h.changeRowBounds(i,lo,hi)
for y2 in sub: h.changeColBounds(y2,0.0,0.0)
h.writeModel(sys.argv[2])
