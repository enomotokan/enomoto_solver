"""niemur の破れた 377 本の出どころと、元の行の係数がまだ締められるか (README の 3 節): python niemur.py 置き場 (ENOMOTO_MIP_PATHCMP=b・PATHCMP_LIGHT=1 が書いた b0.lp・b0.ours)"""
import sys
d=sys.argv[1];C=[];R=[];V=[]
for l in open(d+"/b0.lp"):
    w=l.split()
    if w[0]=="N": n=int(w[1]);m=int(w[3])
    elif w[0]=="C": C.append((float(w[1]),float(w[2]),int(w[3]),float(w[4])))
    elif w[0]=="R": R.append((float(w[1]),float(w[2]),[(int(w[5+2*q]),float(w[6+2*q])) for q in range(int(w[4]))]))
for l in open(d+"/b0.ours"):
    if l[0:2]=="VT": w=l.split();V.append((int(w[1]),int(w[2]),int(w[3]),int(w[4]),*map(float,w[5:8])))
V=[v for v in V if v[0]==1];V.sort(key=lambda v:-v[-1])
for s,ub,k,y,a,b,vi in [v for v in V if abs(v[5]-0.0015625)>1e-9][:2]:
    print(f"\n可変{'上' if ub else '下'}界 x{k} {'<=' if ub else '>='} {a} y{y} + {b}, 違反 {vi}, x={C[k]}, y={C[y]}")
    for i,(lo,up,r) in enumerate(R):
        J=dict(r)
        if k in J and y in J: print("  行",i,"元" if i<m else "カット",lo,up,len(r),[(j,c,C[j]) for j,c in r[:8]])
    print("  x の行の数",sum(k in dict(r) for _,_,r in R[:m]))
two={}
for i,(lo,up,r) in enumerate(R[:m]):
    if len(r)==2:
        for (k,a),(y,b) in (r,r[::-1]):
            for rhs,g in ((up,1),(lo,-1)):
                if abs(rhs)<1e29: two.setdefault((k,y),set()).add(g*a>0)
row={}
for i,(lo,up,r) in enumerate(R[:m]):
    if len(r)>2:
        for k,_ in r:
            if C[k][2]==0: row.setdefault(k,[]).append(i)
from collections import Counter
T=Counter()
for s,ub,k,y,a,b,vi in V:
    opp=bool(two.get((k,y),set())) and bool(ub) not in two[(k,y)]; tight=False;ok=False
    for i in row.get(k,[]):
        lo,up,r=R[i];J=dict(r)
        if y not in J: continue
        for rhs,g in ((up,1),(lo,-1)):
            if abs(rhs)>1e29: continue
            oth=[(j,g*c) for j,c in r if j not in(k,y)];mn=sum(min(c*C[j][0],c*C[j][1]) for j,c in oth);mx=sum(max(c*C[j][0],c*C[j][1]) for j,c in oth)
            vk,vy=g*J[k],g*J[y]
            if (vk>0)!=bool(ub): continue
            v0=(g*rhs-mn)/vk;v1=v0-vy/vk
            if abs(v0-b)<1e-9 or abs(v1-a-b)<1e-9:
                ok=True; mxk=max(vk*C[k][0],vk*C[k][1])
                # y の値でこの行が効かなくなる側 (vy<0 なら y=1) の余り: 正なら係数をまだ締められる
                sl=g*rhs-(mx+mxk+min(vy,0)); tight|=sl<=1e-9; S_=globals().setdefault('S_',[]);S_.append(round(sl,6))
    T[(("同じ組の2項の行は逆向きだけ" if opp else "同じ向きあり/無し"),"元の行が見つかる" if ok else "行なし","係数は締め切り" if tight else "締め余地")]+=1
print(T)
print(Counter(S_))
