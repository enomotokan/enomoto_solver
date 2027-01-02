"""n3div36 の形: python n3.py <MPS> <出す場所>。h = HiGHS の前処理だけ、c = 被覆の行 Σ a x ≥ d ごとに、係数の値 k で割って切り上げた行を足す、
y = 行ごと・係数の値ごとの和を整数の列 y にして足す (Σ x − y = 0、元の行はそのまま)、t = 行ごとの総数を 1 本の整数の列に、cy = c と y"""
import sys,os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from lib import *
def cg(m):
    A=m['A'].tocsr(); rows=[]; rhs=[]
    for i in range(A.shape[0]):
        d=m['rl'][i]; r=A[i]
        if m['ru'][i]<INF or d<=1 or r.data.min()<=0: continue
        for k in sorted(set(r.data)-{1.}):
            q=r.copy(); q.data=np.ceil(r.data/k-1e-9); rows.append(q); rhs.append(np.ceil(d/k-1e-9))
    q=dict(m); q['A']=sp.vstack([m['A'],*rows]).tocsc(); q['rl']=np.r_[m['rl'],rhs]; q['ru']=np.r_[m['ru'],np.full(len(rhs),INF)]; return q,len(rhs)
def ycol(m,per):
    A=m['A'].tocsr(); n=A.shape[1]; rows=[]
    for i in range(A.shape[0]):
        if m['ru'][i]<INF or m['rl'][i]<1: continue
        r=A[i]
        for k in (sorted(set(r.data)) if per else [None]): j=r.indices if k is None else r.indices[r.data==k]; rows.append(j)
    u={tuple(sorted(j)) for j in rows}; rows=[list(x) for x in sorted(u)]; K=len(rows)
    B=sp.csr_matrix((np.ones(sum(map(len,rows))),np.concatenate(rows),np.cumsum([0]+[len(r) for r in rows])),shape=(K,n)); q=dict(m)
    q['A']=sp.bmat([[m['A'],None],[B,-sp.identity(K)]]).tocsc(); q['rl']=np.r_[m['rl'],np.zeros(K)]; q['ru']=np.r_[m['ru'],np.zeros(K)]
    q['c']=np.r_[m['c'],np.zeros(K)]; q['lb']=np.r_[m['lb'],np.zeros(K)]; q['ub']=np.r_[m['ub'],[float(len(r)) for r in rows]]; q['I']=np.r_[m['I'],np.ones(K,bool)]; q['cn']=list(m['cn'])+[f'ysum{i}' for i in range(K)]; return q,K
if __name__=='__main__':
    p=os.path.basename(sys.argv[1]).split('.mps')[0]; h=hpre(read(sys.argv[1])); c,a=cg(h); y,b=ycol(h,True); t,d=ycol(h,False); cy,_=ycol(c,True); print('行',a,'y',b,'t',d)
    for k,q in dict(h=h,c=c,y=y,t=t,cy=cy).items(): q=dict(q); q['rn']=[f'R{i}' for i in range(q['A'].shape[0])]; write(q,f'{sys.argv[2]}/{p}_{k}.mps'); print(k,stat(q),lp(q)[:2],flush=True)
