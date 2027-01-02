"""前処理の後の行のうち、元の LP を締めているのはどれか: python vrow.py <元の MPS> [周]。列の名前で突き合わせ、HiGHS の前処理の後の行を元の問題に、破れた分だけ足していく。
足した行を形ごとに数え、形ごとに外したときの LP の戻りを見る"""
import sys,os; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from lib import *
m=read(sys.argv[1]); H0=highspy.Highs(); H0.setOptionValue("output_flag",False); H0.setOptionValue("threads",1); H0.passModel(toh(m)); H0.presolve(); h=froml(H0.getPresolvedLp())
# 前処理がずらした列 (x = x' + 定数) は、LP の点を後処理で戻して定数を読む
z=lp(h); s=highspy.HighsSolution(); s.col_value=list(z[2]); s.row_value=list(h['A']@z[2]); s.value_valid=True; H0.postsolve(s); X=np.array(H0.getSolution().col_value)
N={c:i for i,c in enumerate(m['cn'])}; n=len(m['c']); P=np.array([N[c] for c in h['cn']]); H=h['A'].tocsr(); q=sp.csr_matrix((H.data,P[H.indices],H.indptr),shape=(H.shape[0],n))
sh=X[P]-z[2]; sh[np.abs(sh)<1e-6]=0; print('ずらした列',(sh!=0).sum(),'整数でないずれ',(np.abs(sh-np.round(sh))>1e-6).sum()); o=h['A']@sh; h['rl']=h['rl']+o; h['ru']=h['ru']+o; h['lb']=h['lb']+sh; h['ub']=h['ub']+sh
def kind(i):
    j=H.indices[H.indptr[i]:H.indptr[i+1]]; v=H.data[H.indptr[i]:H.indptr[i+1]]; B=(h['I']&(h['lb']==0)&(h['ub']==1))[j]; b=lambda k:k if k<4 else '4-9' if k<10 else '10+'
    c=collections.Counter(('B' if f else 'I' if h['I'][x] else 'C')+('+' if a>0 else '-')+('1' if abs(a)==1 else 'k') for a,f,x in zip(v,B,j)); return ' '.join(f'{k}:{b(x)}' for k,x in sorted(c.items()))+f" [{h['rl'][i]:g},{h['ru'][i]:g}]"
def wth(S,keepb=True):
    S=list(S); r=dict(m,cn=None,rn=None); r['A']=sp.vstack([m['A'],q[S]]).tocsc(); r['rl']=np.r_[m['rl'],h['rl'][S]]; r['ru']=np.r_[m['ru'],h['ru'][S]]; return r
# 列の境界の違い
d=[(c,m['lb'][N[c]],m['ub'][N[c]],h['lb'][k],h['ub'][k]) for k,c in enumerate(h['cn']) if (m['lb'][N[c]],m['ub'][N[c]])!=(h['lb'][k],h['ub'][k])]; print('境界が違う列',len(d),d[:6])
z=lp(m); print('元 LP',z[0]); add=set()
for it in range(int(sys.argv[2]) if len(sys.argv)>2 else 12):
    a=q@z[2]; v=np.maximum(h['rl']-a,a-h['ru']); new=[i for i in np.where(v>1e-6)[0] if i not in add]
    if not new: break
    add|=set(int(i) for i in new); z=lp(wth(add)); print('周',it,'足した',len(new),'LP',round(z[0],2),z[1],flush=True)
a=q@z[2]; T=[i for i in add if min(abs(a[i]-h['rl'][i]),abs(a[i]-h['ru'][i]))<1e-7 and abs(z[4][m['A'].shape[0]+sorted(add).index(i) if False else m['A'].shape[0]+list(add).index(i)])>1e-7]
K=collections.Counter(kind(i) for i in T); print('双対が 0 でない足した行',len(T)); [print(c,k) for k,c in K.most_common(15)]
def show(i): j=H.indices[H.indptr[i]:H.indptr[i+1]]; v=H.data[H.indptr[i]:H.indptr[i+1]]; return ' '.join(f"{x:+g}{h['cn'][k]}" for k,x in zip(j,v))+f" [{h['rl'][i]:g},{h['ru'][i]:g}]"
for i in T[:8]: print(h['rn'][i],show(i)[:700])
for k,_ in K.most_common(5): print('この形を外す',k,round(lp(wth([i for i in add if kind(i)!=k]))[0],2),'この形だけ',round(lp(wth([i for i in add if kind(i)==k]))[0],2),flush=True)
