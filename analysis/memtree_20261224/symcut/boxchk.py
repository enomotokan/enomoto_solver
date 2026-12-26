"""広げた固定が最適解の軌道を全部は消していないことの検査 (SYMFIXW)。
python3 boxchk.py 出力 真値.jsonl 版 スレッド 打ち切りの余裕 KEY=VAL,.. MPS..
同じ走を札あり・なしで回し、1 回目の再スタートに渡す問題を書き出して HiGHS で解き比べる。
検出力があるのは、広げた数が 1 以上で、札なしの問題に打ち切り値より良い解があるもの。"""
import sys,os,json,re,subprocess,glob,highspy
out,tru,ver,th,marg,kv=sys.argv[1:7]; S='/tmp/claude-0/s/646460386404/scratchpad/'
T={r['name']:r for r in map(json.loads,open(tru))}
def hs(f):
    h=highspy.Highs(); h.setOptionValue('output_flag',False); h.setOptionValue('threads',1); h.setOptionValue('time_limit',30.0); h.setOptionValue('mip_rel_gap',0.0); h.setOptionValue('mip_abs_gap',0.0)
    h.readModel(f); h.run(); return h.modelStatusToString(h.getModelStatus()),h.getInfo().objective_function_value
for f in map(os.path.abspath,sys.argv[7:]):
    n=os.path.basename(f)[:-4]; tv=T.get(n,{}).get('true')
    if tv is None: continue
    rec=dict(name=n,true=tv)
    for arm,w in (('B','0'),('A','1')):
        d=f'{S}box_{os.getpid()}_{arm}'
        for x in glob.glob(d+'_r*.mps'): os.remove(x)
        env={k:v for k,v in os.environ.items() if not k.startswith('ENOMOTO_')}
        env.update(OPENBLAS_NUM_THREADS='1',PYTHONHASHSEED='0',PYTHONPATH=f'/home/user/es_ab/{ver}/python',ENOMOTO_MIP_THREADS=th,ENOMOTO_T_MIP_SEED='1',ENOMOTO_MIP_LOG='1',ENOMOTO_MIP_SYMCUT='1',ENOMOTO_MIP_SYMFIXW=w,ENOMOTO_MIP_NODE_LIMIT='1',ENOMOTO_MIP_DEBUG_DUMP_RESTART=d,ENOMOTO_MIP_ROOTRESTART2='none',ENOMOTO_T_MIP_RESTART_FIRST_FAC='0.0000001')
        if marg!='-': env['ENOMOTO_MIP_CUTOFF']=repr(tv+float(marg))
        for q in filter(None,kv.split(',')): a,b=q.split('=',1); env[a]=b
        p=subprocess.run([sys.executable,S+'mftool/run.py','--one',f,'5',th,d+'.json'],env=env,capture_output=True,text=True,cwd='/',timeout=300); t=p.stderr+p.stdout
        m=re.search(r'dumped the problem to \S+_r1\.mps \(offset ([^,]+), cutoff ([^,]+), incumbent ([^)]*\)|None)',t)
        if m: rec[arm+'_log']=m.groups()
        m=re.search(r'SYMFIXW: restart 1: (\d+) bounds copied.*?\((\d+) integer.*?(\d+) generators, (\d+) crossed',t)
        if m: rec['w']=list(map(int,m.groups()))
        if os.path.exists(d+'_r1.mps') and (arm=='B' or True): rec[arm]=hs(d+'_r1.mps')
    open(out,'a').write(json.dumps(rec)+'\n')
