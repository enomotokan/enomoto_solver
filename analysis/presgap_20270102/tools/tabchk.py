"""当方の前処理・プロービングの後のクリーク表 (診断 ENOMOTO_MIP_DIAG_PREDUMP の E 行、元の列の番号) に、
(a) つり合いの等式ごしに写したクリーク、(c) 「0 か 2」の点の衝突 が入っているか: python tabchk.py <元の MPS> <PREDUMP の出力>"""
import sys, os
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from onemerge import *
m=read(sys.argv[1]); E=collections.defaultdict(set); kept=set()
for l in open(sys.argv[2]):
    w=l.split()
    if w[0]=='E': a,b=int(w[1]),int(w[2]); E[a].add(b); E[b].add(a)
    elif w[0]=='C' and w[6]=='1': kept.add(int(w[1]))
    elif w[0] in 'HX': print(l.strip())
new=[]; cl,eq,mem=cliques(m,new=new); c=collections.Counter(); pr=collections.Counter()
for q in new:
    L=[f for f in q if f>>1 in kept]
    if len(L)<2: c['残った列が 2 未満']+=1; continue
    t=len(L)*(len(L)-1)//2; h=sum(b in E[a] for i,a in enumerate(L) for b in L[:i]); pr['組']+=t; pr['表にある組']+=h
    c['全部表にある' if h==t else '1 つも無い' if h==0 else '一部だけ']+=1
print('写したクリーク',len(new),dict(c),dict(pr))
A=m['A'].tocsr(); B=m['I']&(m['lb']==0)&(m['ub']==1); c=collections.Counter()
for i in range(A.shape[0]):
    J=A.indices[A.indptr[i]:A.indptr[i+1]]; V=A.data[A.indptr[i]:A.indptr[i+1]]
    if len(J)<2 or len(J)>400 or not B[J].all() or not (V==V[0]).all() or V[0]<0 or m['ru'][i]!=2*V[0] or m['rl'][i]>0: continue
    L=[int(j) for j in J if int(j) in kept]
    if len(L)<2: c['残った列が 2 未満']+=1; continue
    col={}; ok=True
    for r in L:
        if r in col: continue
        col[r]=0; st=[r]
        while st:
            a=st.pop()
            for b in L:
                if b!=a and 2*b not in E[2*a]:
                    if b not in col: col[b]=1-col[a]; st.append(b)
                    elif col[b]==col[a]: ok=False
    c['2 つに分かれる' if ok else '分かれない']+=1
print('右辺 2 の点',dict(c))
