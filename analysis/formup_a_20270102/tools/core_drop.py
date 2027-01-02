"""「芯の緩和」: 費用 0 の 0-1 列 S と、S を含む行を全部落とした問題 (元の緩和なので、その最適値は元の下界) を書き出す: python3 core_drop.py 元.mps[.gz] 出力.mps
埋め直し: python3 core_drop.py 元 - 解ファイル(pickle: 名前→値) は、芯の連続列 (--all なら残した列全部) を固定した元の問題を HiGHS で 20 秒解く"""
from lib import *; import sys,pickle,time
def drop(m,zero=None):
    S=m['I']&(m['c']==0) if zero is None else zero; A=m['A'].tocsr(); hit=np.asarray((A[:,np.where(S)[0]]!=0).sum(1)).ravel()>0
    k=np.where(~S)[0]; r=np.where(~hit)[0]; q=dict(m); q['A']=A[r][:,k].tocsc()
    for a in ('c','lb','ub','I'): q[a]=m[a][k]
    q['rl']=m['rl'][r]; q['ru']=m['ru'][r]; q['cn']=[m['cn'][j] for j in k]; q['rn']=[m['rn'][i] for i in r]; return q,S,hit
if __name__=='__main__':
    m=read(sys.argv[1]); q,S,hit=drop(m); print('落とす 0-1',S.sum(),'/',m['I'].sum(),'落とす行',hit.sum(),'/',len(hit),'残り',stat(q)); t=time.time(); h=hpre(q); print('HiGHS の前処理の後',stat(h),'LP',lp(h)[:2],round(time.time()-t,2)); write(q,sys.argv[2])
