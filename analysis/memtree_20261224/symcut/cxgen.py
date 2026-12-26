"""輪の対称性のある、隙間の小さい集合被覆・分割の塊 (SYMFIXW の検出力のある検査用)。python3 cxgen.py 置き場 始め 終わり
K 個の同じ塊 (双対解が何通りもある) を、塊 i と i+1 にまたがる行で輪につなぐ。群は巡回なのでオービトープにならない。"""
import sys,random
d,a,b=sys.argv[1],int(sys.argv[2]),int(sys.argv[3])
for s in range(a,b):
    r=random.Random(s); K=r.choice([3,3,4,5]); n=r.randint(8,60//K+4); m=r.randint(4,n); eq=r.random()<0.3; u=r.random()<0.6
    c=[r.randint(1,3) if u else r.randint(5,20) for _ in range(n)]
    rows=[]
    pl=[j for j in range(n) if r.random()<0.4]
    for _ in range(m):
        k=r.randint(2,min(6,n)); S=set(r.sample(range(n),k))
        if eq:
            S={j for j in S if j not in pl} or S
            h=sum(j in pl for j in S)
            if h!=1:
                if pl: S={j for j in S if j not in pl}|{r.choice(pl)}
                else: pl=[next(iter(S))]
        rows.append((S,'E' if eq and r.random()<0.5 and sum(j in pl for j in S)==1 else 'G'))
    link=[({(0,j) for j in r.sample(range(n),r.randint(1,3))}|{(1,j) for j in r.sample(range(n),r.randint(1,3))},'G') for _ in range(r.randint(1,4))]
    P=[(j,1) for j in r.sample(range(n),min(n,r.randint(2,5)))]
    cols={(i,j):[('OBJ',c[j])] for i in range(K) for j in range(n)}; R=[]
    def add(t,rhs,S,co=1):
        nm=f'R{len(R)}'; R.append((nm,t,rhs))
        for x in S: cols[x].append((nm,co))
    for i in range(K):
        for S,t in rows: add(t,1,{(i,j) for j in S})
        for S,t in link: add(t,1,{((i+o)%K,j) for o,j in S})
        if r.random()<2: add('L',len(P),{((i+o)%K,j) for o in(0,1) for j,_ in P})
    order=list(cols); r.shuffle(order)
    with open(f'{d}/cx_{s}.mps','w') as f:
        f.write(f'NAME cx{s}\nROWS\n N OBJ\n'+''.join(f' {t} {n_}\n' for n_,t,_ in R)+"COLUMNS\n    M1 'MARKER' 'INTORG'\n")
        for q,x in enumerate(order):
            for nm,v in cols[x]: f.write(f'    X{q} {nm} {v}\n')
        f.write("    M2 'MARKER' 'INTEND'\nRHS\n"+''.join(f'    RHS {n_} {h}\n' for n_,_,h in R)+'BOUNDS\n'+''.join(f' UP BND X{q} 1\n' for q in range(len(order)))+'ENDATA\n')
