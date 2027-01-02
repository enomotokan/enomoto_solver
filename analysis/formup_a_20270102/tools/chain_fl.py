"""線につながった等式の行の流れを、「入り口 p が需要 u をまかなう量の割合 g_pu」の列に置き換えて消す (在庫の言葉なし、容量つきでもよい)。
線: 連続列だけの等式の行を、符号が逆で 2 行に出る列 (つなぎ) で結ぶ 1 本の道。つなぎ以外は 1 行だけに出る (ほかの行にはいくらでも出てよい)。線の行の中で正の係数 = 入り口、負 = 出口、右辺 = 需要 (0 以上だけを扱う)。
置き換え: 入り口 z_p = Σ_u d_u g_pu + Σ_o f_po、出口 z_o = Σ_p f_po、Σ_p g_pu = 1、つなぎ s = (またぐ量の和) + 輪 r (両向きのつなぎがある時だけ、r >= 0)。可変上限 z_p <= M x_p があれば g_pu <= x_p、つなぎの可変上限 s <= M v があれば、u ごとに「そのつなぎをまたぐ g の和 <= v」を足す。
正しさ: 線の上の流れは、入り口から需要・出口への道と、両向きのつなぎの輪に分かれる (流れの分解)。z の値は変えないので、ほかの行・費用はそのまま。python3 chain_fl.py 元.mps[.gz] 出力.mps|-"""
from lib import *; import sys,time
def main(f,out,m=None,verbose=1,strong=1):
    m=m or read(f); A=m['A'].tocsr(); A.sum_duplicates(); C=A.tocsc(); I,lb,ub=m['I'],m['lb'],m['ub']; n=A.shape[1]; ro=lambda i:(A.indices[A.indptr[i]:A.indptr[i+1]],A.data[A.indptr[i]:A.indptr[i+1]]); co=lambda j:(C.indices[C.indptr[j]:C.indptr[j+1]],C.data[C.indptr[j]:C.indptr[j+1]])
    vub={}; vr={}
    for i in range(A.shape[0]):
        J,V=ro(i)
        if len(J)==2:
            for sg,r in ((1,m['ru'][i]),(-1,-m['rl'][i])):
                a=[(j,sg*v) for j,v in zip(J,V)]; p=[q for q in a if q[1]>0]; z=[q for q in a if q[1]<0]
                if r==0 and len(p)==1 and len(z)==1 and not I[p[0][0]] and I[z[0][0]] and lb[z[0][0]]==0 and ub[z[0][0]]==1: vub[p[0][0]]=z[0][0]; vr[i]=(p[0][0],-z[0][1]/p[0][1],z[0][0])
    E=[i for i in range(A.shape[0]) if m['rl'][i]==m['ru'][i] and len(ro(i)[0])>1 and not I[ro(i)[0]].any() and (lb[ro(i)[0]]==0).all()]; ES=set(E); nb=collections.defaultdict(lambda:collections.defaultdict(list))
    for j in range(n):
        if I[j]: continue
        R=[(i,v) for i,v in zip(*co(j)) if i in ES]
        if len(R)==2 and R[0][1]*R[1][1]<0: nb[R[0][0]][R[1][0]].append(j); nb[R[1][0]][R[0][0]].append(j)
    seen=set(); lines=[]
    for i in E:
        if i in seen: continue
        K=[i]; st=[i]; seen.add(i)
        while st:
            a=st.pop()
            for b in nb[a]:
                if b not in seen: seen.add(b); st.append(b); K.append(b)
        if len(K)<3 or any(len(nb[a])>2 for a in K) or sum(len(nb[a])==1 for a in K)!=2: continue
        L=[next(a for a in K if len(nb[a])==1)]
        while True:
            x=[b for b in nb[L[-1]] if b not in L]
            if not x: break
            L.append(x[0])
        lines.append(L)
    sub={}; newc=[]; rows=[]; nd=0; info=[]; drop=set(); cyc=set(); imp={}   # sub[j] = [(新列, 係数)]、新列 = (名, 下限, 上限)
    for L in lines:
        pos={i:t for t,i in enumerate(L)}; scale=[1.]; ok=True
        for t in range(1,len(L)):
            js=nb[L[t-1]][L[t]]; q={round(-scale[-1]*A[L[t-1],j]/A[L[t],j],12) for j in js}
            if len(q)!=1: ok=False; break
            scale.append(q.pop())
        if not ok or any(s<=0 for s in scale): continue
        d=np.array([m['rl'][i]*s for i,s in zip(L,scale)]); sgn=1. if (d>=0).all() and d.any() else -1. if (d<=0).all() and d.any() else 0.
        if not sgn: continue
        if any((lambda R:len(R)>2 or (len(R)==2 and j not in nb[R[0]].get(R[1],())))([a for a in co(j)[0] if a in pos]) for i in L for j in ro(i)[0]): continue   # 線の 2 行に同じ符号で出る列・3 行以上に出る列があれば、流れではない
        d=d*sgn; ins=[];outs=[];ln=[]; done=set()
        for t,i in enumerate(L):
            for j,v in zip(*ro(i)):
                v=v*scale[t]*sgn; R=[a for a in co(j)[0] if a in pos]
                if len(R)==1: (ins if v>0 else outs).append((j,t,abs(v)))
                elif j not in done: done.add(j); o=[a for a in R if a!=i][0]; u=pos[o]; ln.append((j,t,u,abs(v)) if v<0 else (j,u,t,abs(v)))   # (列, 出る行, 入る行, 係数)
        U=[u for u in range(len(L)) if d[u]>0]; F=collections.Counter((min(a,b),b>a) for _,a,b,_ in ln); 
        if any(c>1 for c in F.values()) : continue
        fw={min(a,b):(j,c) for j,a,b,c in ln if b>a}; bw={min(a,b):(j,c) for j,a,b,c in ln if b<a}
        def reach(t,u): return all(k in fw for k in range(t,u)) if u>=t else all(k in bw for k in range(u,t))
        base=len(newc); g={}; h_={}
        def add(nm,l,u): newc.append((nm,l,u)); return len(newc)-1
        ex={j:[] for j,*_ in ins+outs+ln}
        for a,(j,t,c) in enumerate(ins):
            for u in U:
                if reach(t,u): k=add(f'g{nd}_{a}_{u}',0.,1.); g[a,u]=k; ex[j].append((k,d[u]/c)); [ex[(fw if u>t else bw)[q][0]].append((k,d[u]/(fw if u>t else bw)[q][1])) for q in range(min(t,u),max(t,u))]
            for b,(o,u,co_) in enumerate(outs):
                if reach(t,u): k=add(f'h{nd}_{a}_{b}',0.,INF); h_[a,b]=k; ex[j].append((k,1/c)); ex[o].append((k,1/co_)); [ex[(fw if u>t else bw)[q][0]].append((k,1/(fw if u>t else bw)[q][1])) for q in range(min(t,u),max(t,u))]
        def down(j): return all(i in pos or (a>0 and m['rl'][i]==-INF) or (a<0 and m['ru'][i]==INF) for i,a in zip(*co(j)))
        for q in set(fw)&set(bw):
            if m['c'][fw[q][0]]/fw[q][1]+m['c'][bw[q][0]]/bw[q][1]>=0 and down(fw[q][0]) and down(bw[q][0]): continue
            cyc.update((fw[q][0],bw[q][0])); k=add(f'r{nd}_{q}',0.,INF); ex[fw[q][0]].append((k,1/fw[q][1])); ex[bw[q][0]].append((k,1/bw[q][1]))
        for u in U: rows.append(([(k,1.,1) for (a,v),k in g.items() if v==u],1.,1.))
        if strong:
            cum=collections.defaultdict(list)
            for (a,u),k in g.items():
                x=vub.get(ins[a][0])
                if x is not None: rows.append(([(k,1.,1),(x,-1.,0)],-INF,0.))
            for D,s in ((fw,1),(bw,-1)):
                for q,(j,_) in D.items():
                    x=vub.get(j)
                    if x is not None:
                        for u in U:
                            z=[a for a in range(len(ins)) if (a,u) in g and ((ins[a][1]<=q<u) if s>0 else (u<=q<ins[a][1]))]
                            if z: cum[s,u].append((q,x,set(z)))
            for (s,u),Z in cum.items():   # またぐ入り口の組は入れ子。小さい順に差だけを足す
                Z.sort(key=lambda t:len(t[2])); prev=None; old=set()
                for q,x,z in Z:
                    T=[(g[a,u],1.,1) for a in z-old]; 
                    if prev is not None: T.append((prev,1.,1))
                    if len(T)>1: k=add(f'c{nd}_{s}_{q}_{u}',0.,1.); rows.append((T+[(k,-1.,1)],0.,0.))
                    else: k=T[0][0]
                    rows.append(([(k,1.,1),(x,-1.,0)],-INF,0.)); prev,old=k,z
            bo={b[0] for b in outs}
            for j in ex: imp[j]=INF if outs and any(nm.startswith('h') for nm in (newc[k][0] for k,_ in ex[j])) else sum({u:a for (k,a) in ex[j] for u in [newc[k][0].split('_')[2]]}.values())   # 締めた行の下での一番大きい値
        for j,e in ex.items():   # 2 本の線に出る列: 前の線の式と今の線の式を等しくする
            if j in sub: rows.append(([(k,a,1) for k,a in e]+[(k,-a,1) for k,a in sub[j]],0.,0.))
            else: sub[j]=e
        drop|=set(L); nd+=1; info.append((len(L),len(ins),len(outs),len(U)))
    if not nd: 
        if verbose: print('線',len(lines),'置き換え 0'); 
        return m,m,{},info
    keep=[j for j in range(n) if j not in sub]; new={j:i for i,j in enumerate(keep)}; nk=len(keep); r,c,v=[],[],[]; rl,ru,rn=[],[],[]; cost=np.r_[m['c'][keep],np.zeros(len(newc))]
    for j,e in sub.items():
        for k,a in e: cost[nk+k]+=m['c'][j]*a
    def put(T,l,u,nm):
        i=len(rl); rl.append(l); ru.append(u); rn.append(nm); D=collections.defaultdict(float); [D.__setitem__(k,D[k]+a) for k,a in T]; [(r.append(i),c.append(k),v.append(a)) for k,a in D.items() if a]
    for i in range(A.shape[0]):
        if i in drop or (strong and i in vr and vub.get(vr[i][0])==vr[i][2] and vr[i][0] in imp and vr[i][0] not in cyc and imp[vr[i][0]]<=vr[i][1]*(1+1e-12)): continue
        T=[]
        for j,a in zip(*ro(i)): T+= [(nk+k,a*b) for k,b in sub[j]] if j in sub else [(new[j],a)]
        put(T,m['rl'][i],m['ru'][i],m['rn'][i])
    for j,e in sub.items():
        if ub[j]<1e20 and not(j in imp and j not in cyc and imp[j]<=ub[j]): put([(nk+k,b) for k,b in e],-INF,ub[j],f'ub_{j}')
    for T,l,u in rows: put([(nk+k if w else new[k],a) for k,a,w in T],l,u,f'f{len(rl)}')
    q=dict(m,A=sp.csc_matrix((v,(r,c)),shape=(len(rl),nk+len(newc))),c=cost,lb=np.r_[lb[keep],[x[1] for x in newc]],ub=np.r_[ub[keep],[x[2] for x in newc]],I=np.r_[I[keep],np.zeros(len(newc),bool)],rl=np.array(rl,float),ru=np.array(ru,float),cn=[m['cn'][j] for j in keep]+[x[0] for x in newc],rn=rn)
    if verbose: print('線',len(lines),'置き換え',nd,'(行, 入り口, 出口, 需要)',info[:6],'大きさ',A.shape,A.nnz,'→',q['A'].shape,q['A'].nnz,flush=True)
    if out!='-': write(q,out)
    return m,q,sub,info
if __name__=='__main__':
    m,q,sub,_=main(sys.argv[1],sys.argv[2])
    if sub: a=lp(m,tl=25.); b=lp(q,tl=25.); print(sys.argv[1].split('/')[-1],'LP',a[:2],'→',b[:2])
