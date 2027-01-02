"""隠れたナップサック (問題名によらない): 行 Σ a_j y_j >= b (連続・整数の y >= 0) で、正の側の y がどれも y_j <= Σ_k u_jk x_k (x は 0 以上の整数、右辺 0 の可変上限の行。正の側にほかの 0 以上の列があってもよい) を持つとき、
Σ_j Σ_k min(a_j u_jk, b) x_k >= b (負の側の y は 0 以上なので落とすと緩む) を足す。さらに除数 δ ∈ {係数} の MIR で丸めた行も足す。python3 knap_vub.py 元 出力|- [mir 0/1]"""
from lib import *; import sys,time
def main(f,out,mir=1,m=None,verbose=1):
    m=m or read(f); A=m['A'].tocsr(); I=m['I']; B=I&(m['lb']==0)&(m['ub']==1); rl,ru,lb=m['rl'],m['ru'],m['lb']; t0=time.time(); vub={}; n=A.shape[1]
    for i in range(A.shape[0]):   # y <= Σ u x
        J=A.indices[A.indptr[i]:A.indptr[i+1]];V=A.data[A.indptr[i]:A.indptr[i+1]]
        for s,r in ((1,ru[i]),(-1,-rl[i])):
            if r!=0: continue
            p=[(j,s*v) for j,v in zip(J,V) if s*v>0]; q=[(j,-s*v) for j,v in zip(J,V) if s*v<0]
            if p and q and all(lb[j]==0 for j,_ in p) and all(I[j] and lb[j]==0 for j,_ in q):   # 正の側のほかの列は 0 以上なので落とす。x は 0 以上の整数なら一般の整数でもよい
                for y,a in p:
                    if not B[y]: vub.setdefault(y,[]).append({j:v/a for j,v in q})
    new=[];seen=set(); hit=0
    for i in range(A.shape[0]):
        J=A.indices[A.indptr[i]:A.indptr[i+1]];V=A.data[A.indptr[i]:A.indptr[i+1]]
        for s,b in ((1,rl[i]),(-1,-ru[i])):
            if abs(b)>=1e20 : continue
            b=float(b); ok=True; w=collections.defaultdict(float)
            for j,v in zip(J,s*V):
                if v<0: b-=v*lb[j] if lb[j]>-INF else -INF; continue     # 負の側は下限で上から押さえる
                if I[j] and lb[j]==0 and (B[j] or j not in vub): w[j]+=v
                elif lb[j]==0 and j in vub:
                    for x,u in min(vub[j],key=lambda d:sum(d.values())).items(): w[x]+=v*u
                elif m['ub'][j]<1e20: b-=v*m['ub'][j]
                else: ok=False;break
            if not ok or b<=1e-9 or b>=1e20 or len(w)<2 or sum(w.values())<=b: continue
            if not any((j in vub) for j in J): continue
            hit+=1; c={j:min(v,b) for j,v in w.items()}
            R=[(c,b)]
            if mir:
                for d in sorted(set(c.values())):
                    f0=b/d-np.floor(b/d+1e-9)
                    if d>=b-1e-9 or f0<1e-6: 
                        if d<b and f0<1e-6: continue
                    if d==b: continue
                    f0=b/d-np.floor(b/d); up=np.ceil(b/d-1e-9)
                    if f0<1e-6 : continue
                    R.append(({j:np.floor(v/d+1e-9)*f0+min(v/d-np.floor(v/d+1e-9),f0) for j,v in c.items()},up*f0))
                # 大きい側の除数 (b より大きい係数を b に切る前の値で)
            for c_,b_ in R:
                k=(frozenset((j,round(v/b_,9)) for j,v in c_.items()))
                if k not in seen: seen.add(k); new.append((c_,b_))
    k=len(new); M=sp.lil_matrix((k,n)); 
    for i,(c,b) in enumerate(new):
        for j,v in c.items(): M[i,j]=v
    q=dict(m,A=sp.vstack([A,M]).tocsc(),rl=np.r_[rl,[b for _,b in new]],ru=np.r_[ru,np.full(k,INF)],rn=m['rn']+[f'kn{i}' for i in range(k)]) if k else m; el=time.time()-t0
    if verbose: print(f.split('/')[-1],'可変上限のある列',len(vub),'当たる行',hit,'足す行',k,'非零 +',q['A'].nnz-A.nnz,'秒',round(el,2),flush=True)
    if out!='-': write(q,out)
    return m,q,k,el
if __name__=='__main__':
    m,q,k,_=main(sys.argv[1],sys.argv[2],int(sys.argv[3]) if len(sys.argv)>3 else 1); print('LP',lp(m,tl=40)[:2],'→',lp(q,tl=40)[:2])
