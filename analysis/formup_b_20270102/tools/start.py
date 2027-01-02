"""公開解を、列の名前で写しの形の MPS の解に移す: python3 start.py 問題 MPS 出力。名前の残る整数列を固定して残りを解く"""
import sys; from lib import *; import fam
p,f,o=sys.argv[1:4]; m=read(f'../mps/{p}.mps.gz'); x=fam.solution(p,m); print('公開解の目的',m['c']@x+m['off']); v=dict(zip(m['cn'],x)); q=read(f); z=dict(q); z['lb']=q['lb'].copy(); z['ub']=q['ub'].copy(); k=0
for j,nm in enumerate(q['cn']):
    if q['I'][j] and nm in v: z['lb'][j]=z['ub'][j]=round(v[nm]); k+=1
r=lp(z); print('固定',k,'/',len(q['cn']),'結果',r[:2]); y=r[2]
if r[1]=='Optimal': y[q['I']]=np.round(y[q['I']]); ax=q['A']@y; print('破れ',max((q['rl']-ax).max(),(ax-q['ru']).max())); open(o,'w').write('\n'.join(repr(float(a)) for a in y)+'\n')
