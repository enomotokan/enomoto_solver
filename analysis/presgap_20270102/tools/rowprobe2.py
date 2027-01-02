"""行の試し (`rowprobe2.cpp`) を 1 問で数える: python rowprobe2.py <実行ファイル> <MPS> [名前] [段 1 の秒] [段 2 の秒] [1 行の手間の上限 (非零の何倍)] [出す MPS]
row: 前処理の後の問題の行。col: HiGHS の前処理から試し固定 (番号 15) だけを外した形で 0-1 の列を試す = 「数えの列を消さずに試し固定を先にする」順の代わり (MPS が元の問題のとき、mode=col を環境変数 MODE で)"""
import sys,os,json,subprocess,tempfile; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from lib import *
def run(m,ex,t1,t2,mul,mode,x):
    A=m['A'].tocsr(); A.sort_indices(); cl=lambda v:np.clip(np.asarray(v,float),-1e30,1e30); f=tempfile.mktemp(dir=os.environ.get('TMPDIR'))
    with open(f,'wb') as g: np.array([*A.shape,A.nnz],np.int64).tofile(g); [np.asarray(v,t).tofile(g) for v,t in ((A.indptr,np.int32),(A.indices,np.int32),(A.data,float),(cl(m['rl']),float),(cl(m['ru']),float),(cl(m['lb']),float),(cl(m['ub']),float),(m['I'],np.int8),(x,float))]
    r=subprocess.run([ex,f,str(t1),str(t2),str(mul),mode],capture_output=True,text=True,timeout=t1+t2+120); o=f+'.out'; sys.stderr.write(r.stderr); q=dict(m,cn=None,rn=None); M,N=A.shape
    if os.path.exists(o):
        v=np.fromfile(o); os.remove(o); v=np.where(v>=1e29,INF,np.where(v<=-1e29,-INF,v))
        if mode=='row': q['rl'],q['ru'],q['lb'],q['ub']=v[:M],v[M:2*M],v[2*M:2*M+N],v[2*M+N:]
        else: q['lb'],q['ub']=v[:N],v[N:]
    os.remove(f); return json.loads(r.stdout) if r.stdout else dict(err=r.stderr[-200:] or r.returncode),q
if __name__=='__main__':
    ex,p=sys.argv[1:3]; a=sys.argv[3:]+['']*5; nm=a[0] or os.path.basename(p); t1,t2,mul=float(a[1] or 30),float(a[2] or 60),float(a[3] or 50); mode=os.environ.get('MODE','row'); m=read(p)
    if mode=='col': m=hpre(m,32768,time_limit=60.)
    r=dict(p=nm,size=[*map(int,m['A'].shape),int(m['A'].nnz)])
    if not m['A'].nnz: print(json.dumps(r|dict(err='empty'))); sys.exit()
    z=lp(m,tl=60); r['lp']=[z[0],z[1]]; x=z[2] if len(z[2])==m['A'].shape[1] else np.zeros(m['A'].shape[1]); s,q=run(m,ex,t1,t2,mul,mode,x); r|=s
    if r.get('hit1',0)+r.get('hit2',0)+r.get('fixed',0) and z[1]=='Optimal': w=lp(q,tl=60); r['lp2']=[w[0],w[1]]
    if mode=='col' and r.get('fixed'):                       # 固定のうち「数えの列」(Σ x = y の形の等式にいる、係数の符号が 1 つだけ逆) の数
        A=m['A'].tocsr(); cnt=set()
        for i in np.where(m['rl']==m['ru'])[0]:
            v=A.data[A.indptr[i]:A.indptr[i+1]]; J=A.indices[A.indptr[i]:A.indptr[i+1]]
            if len(v)>3 and (np.abs(v)==abs(v[0])).all() and m['rl'][i]==0:
                for s in (1,-1):
                    k=np.where(v*s>0)[0]
                    if len(k)==1: cnt.add(int(J[k[0]]))
        F=(q['lb']==q['ub'])&(m['lb']!=m['ub']); r['count_cols']=len(cnt); r['count_fixed']=int(sum(F[j] for j in cnt)); r['count_fixed1']=int(sum(F[j] and q['lb'][j]==1 for j in cnt))
    print(json.dumps(r),flush=True)
    if a[4]: write(dict(q,rn=[f'R{i}' for i in range(q['A'].shape[0])]),a[4])
