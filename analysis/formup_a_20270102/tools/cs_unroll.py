"""csched007: 資源の鎖 z_t - z_{t-1} = Σ... をほどき、z_t = Σ_j c_j (動いている仕事) を 1 本の行に書く。python3 cs_unroll.py"""
from lib import *; import pickle,os,time
W=os.environ['W']; m,g=pickle.load(open(f'{W}/w/csched007.pkl','rb')); A=m['A'].tocsr(); N=m['cn']; x=np.load(f'{W}/w/csched007.opt.npy')
Z=[j for j,n in enumerate(N) if n.startswith('z#')]; print('z',len(Z),'上限',collections.Counter(zip(m['lb'][Z],m['ub'][Z])),'最適',x[Z][:40])
zs=set(Z); ch={}; row0=None
for i in range(A.shape[0]):
    s,e=A.indptr[i:i+2]; J=A.indices[s:e];V=A.data[s:e]; z=[(j,v) for j,v in zip(J,V) if j in zs]
    if len(z)==2: ch[i]=(dict(z),{j:v for j,v in zip(J,V) if j not in zs},m['rl'][i],m['ru'][i])
    elif z: print('z 1 本の行',m['rn'][i],' '.join(f"{v:+g}{N[j]}" for j,v in zip(J,V))[:200],m['rl'][i],m['ru'][i]); row0=i
print('鎖の行',len(ch),collections.Counter((a,b) for _,_,a,b in ch.values()))
i=list(ch)[30]; s,e=A.indptr[i:i+2]; print(' '.join(f"{v:+g}{N[j]}" for j,v in zip(A.indices[s:e],A.data[s:e])),m['rl'][i])
# 端から順に: val[z] = {列: 係数}, 定数
val={}
def expr(i,zt):   # z_t をほかの列で
    pass
if row0 is not None:
    s,e=A.indptr[row0:row0+2]; d=dict(zip(A.indices[s:e],A.data[s:e])); z=[j for j in d if j in zs][0]; c=d.pop(z); val[z]=({j:-v/c for j,v in d.items()},m['rl'][row0]/c)
todo=dict(ch); pr=True
if not val: # 始まりの z は固定か調べる
    f=[z for z in Z if m['lb'][z]==m['ub'][z]]; print('固定の z',[(N[z],m['lb'][z]) for z in f]); 
    for z in f: val[z]=({},m['lb'][z])
while todo and pr:
    pr=False
    for i in list(todo):
        d,o,r,_=todo[i]; (a,va),(b,vb)=d.items()
        if b in val: a,va,b,vb=b,vb,a,va
        if a in val and b not in val:
            e,k=val[a]; w=collections.defaultdict(float)
            for j,v in e.items(): w[j]-=va*v/vb
            for j,v in o.items(): w[j]-=v/vb
            val[b]=({j:v for j,v in w.items() if abs(v)>1e-9},(r-va*k)/vb); del todo[i]; pr=True
        elif a in val: del todo[i]
print('ほどけた z',len(val),'残り',len(todo)); L=[(len(e),min(e.values(),default=0),max(e.values(),default=0),k) for e,k in val.values()]; print('行の長さ 平均',np.mean([a for a,*_ in L]),'最大',max(a for a,*_ in L),'係数',min(a[1] for a in L),max(a[2] for a in L),'定数',collections.Counter(a[3] for a in L).most_common(3))
pickle.dump((val,Z),open(f'{W}/w/cs.pkl','wb'))
