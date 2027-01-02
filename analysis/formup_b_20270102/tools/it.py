"""前処理と族の書き換えを交互に: python3 it.py 問題 回数 [写しを書く頭]。a: 先に元の形で書き換え、b: 先に前処理"""
import sys; from lib import *; import fam
p=sys.argv[1]; N=int(sys.argv[2]); m0=read(f'../mps/{p}.mps.gz'); h=hpre(m0); print(p,'元の前処理の後',stat(h),'LP',lp(h)[0])
if len(sys.argv)>3: write(h,f'{sys.argv[3]}.hp.mps')
X=[]; q,_=fam.merge(h); G,F,c,K,drop=fam.detect(q,ext=X); M,b=fam.mat(F,len(q['c'])); q=fam.addext(fam.rep(q,M,b,drop),X); l=lp(q)[0]; q=hpre(q); print('写し: 組',len(X),'式',len(F),'外す',len(drop),'LP',l,'前処理の後',stat(q),'LP',lp(q)[0],flush=True)
if len(sys.argv)>3: write(q,f'{sys.argv[3]}.X.mps')
for nm,q in (('b',h),):
    for i in range(N):
        q,_=fam.merge(q); G,F,c,K,drop=fam.detect(q)
        if not F: print(nm,i,'式なし'); break
        M,b=fam.mat(F,len(q['c'])); z=fam.append(q,M,b); q=fam.rep(q,M,b,drop); l=lp(q)[0];
        if nm=='b' and i==0 and len(sys.argv)>3: write(z,f'{sys.argv[3]}.F.mps'); write(q,f'{sys.argv[3]}.FR.mps')
        q=hpre(q); print(nm,i,'式',len(F),'外す',len(drop),'LP',l,'前処理の後',stat(q),'LP',lp(q)[0],flush=True)
    if nm=='b' and len(sys.argv)>3: write(q,f'{sys.argv[3]}.FRn.mps')
