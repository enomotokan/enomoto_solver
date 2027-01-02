"""doon の枠ごとに「入る側 (t >= a の 0-1)」「出る側 (t <= b の 0-1)」の組が当方のクリーク表にあるかを数える。表 = PREDUMP の E 行 (辺) + 前処理の後の行から出るクリーク (長い行は辺に書き出されない)。
work の場所で: python tabchk2.py <元の MPS> <PREDUMP> <DUMP_PRESOLVED2 の MPS (列の順は元と同じ)>"""
import onemerge
from onemerge import *; import pickle,sys
exec(open(__file__.replace('tabchk2','d3')).read().split("m=pickle")[0].replace('from lib import *; ','').replace('def merge(','def bigm('))
m=read(sys.argv[1]); N={x:i for i,x in enumerate(m['cn'])}; E=collections.defaultdict(set); g=read(sys.argv[3]); kept={int(j) for j in np.where(g['lb']<g['ub'])[0]}
for l in open(sys.argv[2]):
    w=l.split()
    if w[0]=='E': a,b=int(w[1]),int(w[2]); E[a].add(b); E[b].add(a)
new=[]; cl,eq,mem=cliques(g,new=new); k0=len(cl)-len(new); print('行からのクリーク',k0,'等式ごしに写した新しいクリーク',len(new))
h=pickle.load(open('doon_h.pkl','rb')); lo,up,drop,_=bigm(h); A=h['A'].tocsr(); C=h['A'].tocsc(); o=lambda x: N[h['cn'][x]]; cnt=collections.Counter(); tot=collections.Counter(); sz=collections.Counter()
for z in lo:
    r=collections.Counter(i for x in list(lo[z])+list(up[z]) for i in C.indices[C.indptr[x]:C.indptr[x+1]] if not drop[i]); i=max((i for i in r if h['rl'][i]==h['ru'][i]==0),key=lambda i:r[i])
    J=A.indices[A.indptr[i]:A.indptr[i+1]]; V=A.data[A.indptr[i]:A.indptr[i+1]]; P=J[V>0]; Q=J[V<0]
    if sum(x in lo[z] for x in P)<sum(x in lo[z] for x in Q): P,Q=Q,P
    s=[]
    for nm,K in (('入る側',P),('出る側',Q)):
        L=[2*o(x) for x in K if o(x) in kept]; t=len(L)*(len(L)-1)//2; s.append(len(L))
        row=lambda a,b: any(c<k0 for c in mem[a]&mem[b]); e=sum(b in E[a] for p,a in enumerate(L) for b in L[:p]); u=sum(b in E[a] or row(a,b) for p,a in enumerate(L) for b in L[:p])
        v=sum(b in E[a] or not mem[a].isdisjoint(mem[b]) for p,a in enumerate(L) for b in L[:p])
        tot[nm,'組']+=t; tot[nm,'辺']+=e; tot[nm,'辺 + 行']+=u; tot[nm,'写しも足す']+=v
        whole=set.intersection(*[mem[a] for a in L]); cnt[nm,'1 本の行に全部' if any(c<k0 for c in whole) else '写せば 1 つのクリーク' if whole else '無し']+=1
    sz[tuple(s)]+=1
print('枠',len(lo),'前処理で残った大きさ (入, 出)',sz.most_common(5)); print(dict(cnt)); print(dict(tot))
