from lib import *; import pickle,os
W=os.environ['W']; m,g=pickle.load(open(f'{W}/w/neos-5107597-kakapo.pkl','rb')); A=m['A'].tocsr(); N=m['cn']; x=np.load(f'{W}/w/neos-5107597-kakapo.opt.npy')
print('目的',[(N[j],m['c'][j],m['lb'][j],m['ub'][j],x[j]) for j in np.where(m['c'])[0]])
c=[j for j in range(len(N)) if not m['I'][j]]; 
E=[];P=collections.defaultdict(list)
for i in range(A.shape[0]):
    s,e=A.indptr[i:i+2]; J=A.indices[s:e];V=A.data[s:e]; b=m['I'][J]
    if not b.any(): E.append((' '.join(f"{v:+g}{N[j]}" for j,v in zip(J,V)),m['rl'][i],m['ru'][i])); continue
    k=J[b][0]; B=V[b][0]; q=[(j,v) for j,v in zip(J,V) if j!=k]; to=[j for j,v in q if v>0][0]; fr=[j for j,v in q if v<0][0]
    P[k].append((fr,to,m['rl'][i],B))
print('連続だけの行'); [print('  ',*e) for e in E]
print('1 列の行の数',collections.Counter(len(v) for v in P.values()))
D=collections.Counter(); sep={}
for k,L in P.items():
    for fr,to,r,B in L: p=r if B>0 else r-B; sep[N[fr],N[to],N[k]]=p; D[(p if B>0 else r-0 if 0 else r)]+=1
print('間隔 (y で効く)',D.most_common(20))
# 対ごとの分離の値: fr->to で必要な間
need=collections.defaultdict(set)
for k,L in P.items():
    for fr,to,r,B in L: need[fr,to].add(r if B>0 else r)   # B>0: y=0 で to-fr>=r ; B<0: y=1 で >= r-B
    for fr,to,r,B in L:
        if B<0: need[fr,to].discard(r); need[fr,to].add(r-B)
S={N[a] for a,b in need}|{N[b] for a,b in need}; print('順序に出る点',len(S),'有向の対',len(need),collections.Counter(tuple(sorted(v)) for v in need.values()).most_common(8))
print('最適解の開始',sorted((round(x[j]),N[j]) for j in c if N[j] in S))
big=[(N[a],N[b],v) for (a,b),v in need.items() if max(v)>1]; print('間が長い対',len(big),big[:30])
