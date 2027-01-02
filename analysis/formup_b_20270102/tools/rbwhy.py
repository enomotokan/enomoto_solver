"""行の束の勝ち負けの訳: 足した行の数・密さ、根の LP、根の終わりの下界、木での下界の動き (TRSTAT)、節の速さ、1 節の反復"""
from lib import *
import gzip,re,json,sys
L='/home/user/enomoto_solver/analysis/formup_b_20270102/logs/'
D=dict(glass4=('glass4','rb_glass4.mps','rb'),uct=('uct-subprob','uct.rb3.mps','rb300'),blp=('blp-ic98','rb_blp-ic98.mps','rb'),nidda=('neos-3754480-nidda','rb_neos-3754480-nidda.mps','rb'),nexp=('nexp-150-20-8-5','rb_nexp-150-20-8-5.mps','rb'),ic97=('ic97_potential','rb_ic97_potential.mps','rb'))
if len(sys.argv)>1: D={p:(p,'rb_'+p+'.mps','rb') for p in sys.argv[1:]}
for k,(nm,f,t) in D.items():
    a=read('../mps/'+nm+'.mps.gz') if __import__('os').path.exists('../mps/'+nm+'.mps.gz') else read('../mps/'+nm+'.mps'); b=read(f)
    A,B=a['A'],b['A']; r=B.shape[0]-A.shape[0]; E=B.tocsr()[-r:]; ln=np.diff(E.indptr); print(f'\n{k}: 行 {A.shape[0]} 列 {A.shape[1]} 非零 {A.nnz} (平均 {A.nnz/A.shape[0]:.1f}) / 足した行 {r} 非零 {E.nnz} 中央 {np.median(ln):.0f} 最大 {ln.max()} → 非零 {B.nnz/A.nnz:.2f} 倍')
    for s in (1,2,3):
        for tag in ('orig',t):
            try: x=gzip.open(f'{L}{k}_{tag}_s{s}.log.gz','rt').read()
            except FileNotFoundError: continue
            lp=re.findall(r'root LP ([-0-9.e]+) \(',x); tr=[(float(u),int(n),float(q),float(w)) for u,n,q,w in re.findall(r'TRSTAT: due outer ([0-9.]+).*? nodes (\d+) .*? lb ([-0-9.e]+) root_lb ([-0-9.e]+)',x)]
            at=lambda T:min(tr,key=lambda z:abs(z[0]-T))[2] if tr and tr[-1][0]>T*.7 else None
            it=re.search(r'RANGECHK: dual simplex iterations (\d+)',x); j=json.loads([l for l in x.split('\n') if l.startswith('{"status"')][-1])
            print(f"  s{s} {tag:6} LP {lp[:1]} 再開 {len(lp)-1} 根末 {tr[0][3] if tr else None} 30s {at(30)} 100s {at(100)} 終 {j['bound']:.6g} 節/秒 {j['nodes']/j['time']:.0f} 反復/節 {int(it[1])/max(1,j['nodes']):.1f}" if it else (s,tag))
