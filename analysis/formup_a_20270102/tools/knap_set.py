"""隠れたナップサックの「行の組」版: 流れの保存の行を組 S に足し合わせ (中の枝は消える)、残った入る枝を可変上限で置き換えて Σ min(u,b) x >= b。
組は LP 解から育てる: 1 行から始め、足すと破れが増える隣の行を 1 本ずつ。python3 knap_set.py 元 秒 最大の行数 [出力]"""
from lib import *; import sys,time
def main(f,TL,KM,out='-'):
    m=read(f); A=m['A'].tocsr(); C=A.tocsc(); I=m['I']; lb,ub,rl,ru=m['lb'],m['ub'],m['rl'],m['ru']; n=A.shape[1]; B=I&(lb==0)&(ub==1); vub={}; T0=time.time()
    for i in range(A.shape[0]):
        J=A.indices[A.indptr[i]:A.indptr[i+1]];V=A.data[A.indptr[i]:A.indptr[i+1]]
        for s,r in ((1,ru[i]),(-1,-rl[i])):
            if r!=0: continue
            p=[(j,s*v) for j,v in zip(J,V) if s*v>0]; q=[(j,-s*v) for j,v in zip(J,V) if s*v<0]
            if p and q and all(lb[j]==0 for j,_ in p) and all(I[j] and lb[j]==0 for j,_ in q):
                for y,a in p:
                    if not B[y] and y not in vub: vub[y]={j:v/a for j,v in q}
    R=[i for i in range(A.shape[0]) if any(j in vub for j in A.indices[A.indptr[i]:A.indptr[i+1]]) and not (I[A.indices[A.indptr[i]:A.indptr[i+1]]]).any()]; row={i:dict(zip(A.indices[A.indptr[i]:A.indptr[i+1]],A.data[A.indptr[i]:A.indptr[i+1]])) for i in R}
    def cut(w,l,x):    # Σ w y >= l
        c=collections.defaultdict(float); b=l; side=0.
        for y,v in w.items():
            if v<0:
                if lb[y]!=0: return None
            elif y in vub and v*sum(u*x[k] for k,u in vub[y].items())<=1e300:
                for k,u in vub[y].items(): c[k]+=v*u
            elif ub[y]<1e20: b-=v*ub[y]
            else: return None
        if b<=1e-6: return None
        r={k:min(v,b) for k,v in c.items()}; best=(1-sum(v*x[k] for k,v in r.items())/b,r,b)
        for d in sorted(set(r.values())):      # MIR の除数
            f0=b/d-np.floor(b/d+1e-9)
            if f0<1e-6 or d>=b: continue
            q={k:np.floor(v/d+1e-9)*f0+min(v/d-np.floor(v/d+1e-9),f0) for k,v in r.items()}; rb=np.ceil(b/d-1e-9)*f0; z=1-sum(v*x[k] for k,v in q.items())/rb
            if z>best[0]+1e-9: best=(z,q,rb)
        return best
    h=highspy.Highs(); h.setOptionValue('output_flag',False); h.setOptionValue('threads',1); h.passModel(toh(dict(m,I=np.zeros(n,bool)))); h.run(); print(f.split('/')[-1],'保存の行',len(R),'可変上限のある列',len(vub),'LP',h.getInfo().objective_function_value,flush=True); allc=[]; rd=0
    while time.time()-T0<TL:
        x=np.array(h.getSolution().col_value); L=[]; rd+=1
        for i in R:
            for s in (1,-1):
                S={i}; w={j:s*v for j,v in row[i].items()}; l=s*(rl[i] if s>0 else ru[i]); 
                if abs(l)>1e20: continue
                best=None
                while len(S)<=KM:
                    c=cut(w,l,x)
                    if c and c[0]>1e-3 and (best is None or c[0]>best[0]): best=c
                    # 隣: 入る側の枝の反対の端で、いまの LP の流れが多い行
                    cand=collections.Counter()
                    for y,v in w.items():
                        if v>1e-9 and x[y]>1e-9:
                            for k in C.indices[C.indptr[y]:C.indptr[y+1]]:
                                if k in row and k not in S: cand[k]+=v*x[y]
                    ok=False
                    for k,_ in cand.most_common(4):
                        t=next((-w[y]/row[k][y] for y in row[k] if w.get(y,0)>1e-9 and x[y]>1e-9),None)
                        if t is None: continue
                        e=t*(rl[k] if t>0 else ru[k])
                        if abs(e)>1e20: continue
                        l+=e; S.add(k); ok=True
                        for y,v in row[k].items():
                            w[y]=w.get(y,0.)+t*v
                            if abs(w[y])<1e-9: del w[y]
                        break
                    if not ok: break
                if best: L.append(best)
        sn=set(); K=[]
        for z,c,b in sorted(L,key=lambda a:-a[0]):
            k=frozenset((j,round(v/b,7)) for j,v in c.items())
            if k not in sn: sn.add(k); K.append((c,b))
        K=K[:200]
        if not K: print('破れなし'); break
        for c,b in K: h.addRow(float(b),INF,len(c),np.array(list(c),dtype=np.int32),np.array(list(c.values()),float))
        o=h.getInfo().objective_function_value; h.run(); allc+=K; v=h.getInfo().objective_function_value
        if rd<4 or rd%5==0: print(rd,len(K),'LP',round(v,4),round(time.time()-T0,1),flush=True)
        if abs(v-o)<1e-7*max(1,abs(v)): break
    print('終わり',rd,'行',len(allc),'LP',h.getInfo().objective_function_value,round(time.time()-T0,1))
    return m,allc
if __name__=='__main__':
    m,K=main(sys.argv[1],float(sys.argv[2]),int(sys.argv[3]))
    import os; p=sys.argv[1].split('/')[-1].split('.')[0]; f=f"{os.environ['W']}/w/{p}.opt.npy"
    if os.path.exists(f) and K: x=np.load(f); print('最適解の破れの最大',max(b-sum(v*x[j] for j,v in c.items()) for c,b in K))
    if len(sys.argv)>4 and K:
        M=sp.lil_matrix((len(K),len(m['c'])))
        for i,(c,b) in enumerate(K):
            for j,v in c.items(): M[i,j]=v
        write(dict(m,A=sp.vstack([m['A'],M.tocsc()]).tocsc(),rl=np.r_[m['rl'],[b for _,b in K]],ru=np.r_[m['ru'],np.full(len(K),INF)],rn=m['rn']+[f'ks{i}' for i in range(len(K))]),sys.argv[4])
