from lib import *; import fam
p='traininstance2'; m=read(f'../mps/{p}.mps.gz'); x=fam.solution(p,m); v=dict(zip(m['cn'],x))
def t(nm,q):
    z=dict(q); z['lb']=q['lb'].copy(); z['ub']=q['ub'].copy(); k=0; out=[]
    for j,c in enumerate(q['cn']):
        if q['I'][j] and c in v:
            r=round(v[c]); k+=1
            if not q['lb'][j]-1e-6<=r<=q['ub'][j]+1e-6: out.append((c,v[c],q['lb'][j],q['ub'][j]))
            z['lb'][j]=z['ub'][j]=r
    print(nm,stat(q),'固定',k,'境界の外',len(out),out[:3],lp(z)[:2],flush=True)
t('元',m); q,_=fam.merge(m); t('元のまとめ',q); X=[]; G,F,c,K,d=fam.detect(q,ext=X); M,b=fam.mat(F,len(q['c'])); t('元→写し (前処理なし)',fam.addext(fam.rep(q,M,b,d),X))
h=hpre(m); t('HiGHS の前処理',h); q,_=fam.merge(h); t('そのまとめ',q); X=[]; G,F,c,K,d=fam.detect(q,ext=X); M,b=fam.mat(F,len(q['c'])); w=fam.addext(fam.rep(q,M,b,d),X); t('前処理→写し',w); t('もう一度前処理',hpre(w))
