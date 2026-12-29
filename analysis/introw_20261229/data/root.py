"""前処理と根 (または時間まで) を回し、1 の単位の判定が効いたか (INTROW の行) を出す。root.py 版 名簿(0=240 1=P58) ノード上限 秒 並列 [札の値] """
import json,os,re,subprocess,sys; from concurrent.futures import ThreadPoolExecutor; from pathlib import Path
S='/tmp/claude-0/s/336656082733/scratchpad'; R='/home/user/enomoto_solver'
lib,w,nl,tl,J=sys.argv[1],int(sys.argv[2]),sys.argv[3],sys.argv[4],int(sys.argv[5]); v=sys.argv[6] if len(sys.argv)>6 else '1'
N=json.load(open(S+'/names.json')); L=N[1] if w else N[0]
out=f'{S}/root_{lib}_{w}_{nl}_{v}.jsonl'; done={json.loads(l)['p'] for l in open(out)} if os.path.exists(out) else set()
def go(p):
    m=f'{S}/mps/{p}.mps'
    if p in done: return
    if not os.path.exists(m): print(p,'ファイルなし',flush=True); return
    e={k:x for k,x in os.environ.items() if not k.startswith('ENOMOTO_')}; e.update(PYTHONPATH=f'{S}/{lib}',OPENBLAS_NUM_THREADS='1',ENOMOTO_MIP_LOG='1',ENOMOTO_MIP_THREADS='1',ENOMOTO_T_MIP_SEED='1',ENOMOTO_DEBUG_INTROW='1',ENOMOTO_T_MIP_INTROW=v)
    if nl!='-': e['ENOMOTO_MIP_NODE_LIMIT']=nl
    try: r=subprocess.run([sys.executable,R+'/scripts/run_miplib_benchmark.py','--worker-ours',m,'--time-limit',tl,'--threads','1'],env=e,capture_output=True,text=True,errors='replace',cwd='/',timeout=float(tl)*2+120); t,o=r.stderr,r.stdout
    except subprocess.TimeoutExpired as x: t,o=(x.stderr or b'').decode(errors='replace'),''
    q=next((json.loads(l) for l in reversed(o.splitlines()) if l.startswith('{')),{})
    d=dict(p=p,hit='INTROW: a row' in t,st=q.get('status'),obj=q.get('objective'),nodes=q.get('nodes'),time=q.get('time'))
    open(out,'a').write(json.dumps(d)+'\n')
    if d['hit'] or d['st'] is None: print(d,flush=True)
with ThreadPoolExecutor(J) as ex: list(ex.map(go,L))
print('済み',len(open(out).readlines()),'/',len(L))
