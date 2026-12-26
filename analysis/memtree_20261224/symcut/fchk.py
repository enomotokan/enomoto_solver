"""再スタートで渡す問題に、打ち切り値より良い解が全部残っているかの検査 (SYMCUT の理屈 F(P) = F(P0))。
python3 fchk.py 出力 真値.jsonl 版 スレッド 種 余裕 KEY=VAL,.. MPS..
見つけた解を捨てる版で解き、再スタートのたびに書き出した p (解いていた問題) の、打ち切り値より良い解を乱数の目的で最大 24 個選び、
生成元で写した像も足して、q (渡す問題) の行と境界を満たすかを見る。"""
import sys,os,json,re,subprocess,glob,random,ast
import numpy as np, highspy
out,tru,ver,th,seed,marg,kv=sys.argv[1:8]; S='/tmp/claude-0/s/646460386404/scratchpad/'
T={r['name']:r for r in map(json.loads,open(tru))}
def load(f):
    h=highspy.Highs(); h.setOptionValue('output_flag',False); h.setOptionValue('threads',1); h.setOptionValue('time_limit',10.0); h.readModel(f); return h
def mat(h):
    lp=h.getLp(); A=lp.a_matrix_; st=np.array(A.start_); ix=np.array(A.index_); v=np.array(A.value_)
    if str(A.format_).endswith('kRowwise'): r=np.repeat(np.arange(lp.num_row_),np.diff(st)); c=ix
    else: c=np.repeat(np.arange(lp.num_col_),np.diff(st)); r=ix
    M=np.zeros((lp.num_row_,lp.num_col_)); M[r,c]=v; return lp,M
def viol(lp,M,x):
    a=M@x; g=lambda l,u,y:max(0,float(np.max(np.array(l)-y,initial=0)),float(np.max(y-np.array(u),initial=0)))
    return max(g(lp.row_lower_,lp.row_upper_,a),g(lp.col_lower_,lp.col_upper_,x))
env={k:v for k,v in os.environ.items() if not k.startswith('ENOMOTO_')}
env.update(OPENBLAS_NUM_THREADS='1',PYTHONHASHSEED='0',PYTHONPATH=f'/home/user/es_ab/{ver}/python',ENOMOTO_MIP_THREADS=th,ENOMOTO_T_MIP_SEED=seed,ENOMOTO_MIP_LOG='1',ENOMOTO_MIP_ROOTRESTART2='none',ENOMOTO_T_MIP_RESTART_FIRST_FAC='0.0000001')
if marg!='-': env['ENOMOTO_MIP_DEBUG_HIDE_SOL']='1'
for q in filter(None,kv.split(',')): a,b=q.split('=',1); env[a]=b
for f in map(os.path.abspath,sys.argv[8:]):
    n=os.path.basename(f)[:-4]; tv=T.get(n,{}).get('true')
    if tv is None: continue
    d=f'{S}fc_{os.getpid()}'
    for x in glob.glob(d+'_*'): os.remove(x)
    e=dict(env,ENOMOTO_MIP_SYMCUT_DUMP=d,**({} if marg=='-' else dict(ENOMOTO_MIP_CUTOFF=repr(tv+float(marg)))))
    p=subprocess.run([sys.executable,S+'mftool/run.py','--one',f,'3',th,d+'.json'],env=e,capture_output=True,text=True,cwd='/',timeout=300); t=p.stderr
    rec=dict(name=n,panic='panicked' in t,cut=re.findall(r'SYMCUT: restart (\d+): (\d+) generators hold in the rows, (\d+) .*?\(of (\d+)',t),w=re.findall(r'SYMFIXW: restart (\d+): (\d+) bounds.*?(\d+) generators, (\d+) crossed',t),of=re.findall(r'orbital fixing \((\d+) generators\): fixed (\d+) bounds at (\d+) nodes, pruned (\d+)',t),st=[])
    R=random.Random(n)
    for k in range(1,9):
        if not os.path.exists(f'{d}_{k}.txt'): break
        L=open(f'{d}_{k}.txt').read().split('\n'); nodes,cut,off=L[0].split(); gens=ast.literal_eval(L[1]); cut=float(cut)
        h=load(f'{d}_{k}_p.mps'); lp,M=mat(h); lq,Q=mat(load(f'{d}_{k}_q.mps')); c=np.array(lp.col_cost_); N=lp.num_col_
        h.addRow(-highspy.kHighsInf,cut-1e-6-lp.offset_,N,np.arange(N,dtype=np.int32),c); P={}
        cnt=0
        for it in range(24):
            h.changeColsCost(N,np.arange(N,dtype=np.int32),np.array([R.uniform(-1,1) for _ in range(N)]) if it else c); h.run()
            if h.modelStatusToString(h.getModelStatus())!='Optimal': break
            x=np.array(h.getSolution().col_value); ii=[j for j in range(N) if int(lp.integrality_[j])==1]; x[ii]=np.round(x[ii]); P[tuple(np.round(x,6))]=x; cnt+=1
        todo=list(P.values())
        while todo and len(P)<400:
            x=todo.pop()
            for g in gens:
                y=np.empty(N); y[np.array(g)]=x; q_=tuple(np.round(y,6))
                if q_ not in P: P[q_]=y; todo.append(y)
        same=N==lq.num_col_; bad=0; ps=0
        if same:
            for y in P.values():
                if viol(lp,M,y)>1e-6 or c@y+lp.offset_>cut-1e-7: continue
                ps+=1; bad+=viol(lq,Q,y)>1e-6
        rec['st'].append(dict(k=k,nodes=int(nodes),gens=len(gens),F=ps,bad=bad,same=same,tight=int(np.sum(np.array(lq.col_lower_)>np.array(lp.col_lower_))+np.sum(np.array(lq.col_upper_)<np.array(lp.col_upper_))) if same else None,rows=lq.num_row_-lp.num_row_))
    open(out,'a').write(json.dumps(rec)+'\n')
