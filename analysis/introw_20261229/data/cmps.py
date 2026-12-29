import json,os,re,subprocess,sys; from concurrent.futures import ThreadPoolExecutor
S='/tmp/claude-0/s/336656082733/scratchpad'; R='/home/user/enomoto_solver'
def run(p,v):
    e={k:x for k,x in os.environ.items() if not k.startswith('ENOMOTO_')}; e.update(PYTHONPATH=S+'/new3',OPENBLAS_NUM_THREADS='1',ENOMOTO_MIP_LOG='1',ENOMOTO_MIP_THREADS='1',ENOMOTO_T_MIP_SEED=os.environ['SD'],ENOMOTO_T_MIP_INTROW=v,**({'ENOMOTO_MIP_NODE_LIMIT':sys.argv[1]}))
    r=subprocess.run([sys.executable,R+'/scripts/run_miplib_benchmark.py','--worker-ours',f'{S}/mps/{p}.mps','--time-limit','900','--threads','1'],env=e,capture_output=True,text=True,errors='replace',cwd='/')
    open(f'{S}/cmps_{p}_{v}_{os.environ["SD"]}.log','w').write(r.stderr); q=next((json.loads(l) for l in reversed(r.stdout.splitlines()) if l.startswith('{')),{})
    return [re.sub(r"\d+(\.\d+)?(e-?\d+)? ?(ms|s|%|MB|GB)\b|\d+(\.\d+)?%|t \d+\.\d+|^ +\d+\.\d+s","T",l) for l in r.stderr.splitlines()],(q.get('status'),q.get('nodes'),q.get('objective'),q.get('best_bound'))
with ThreadPoolExecutor(2) as ex:
    F={p:[ex.submit(run,p,v) for v in '01'] for p in sys.argv[2:]}
    for p,(f,g) in F.items():
        (a,x),(b,y)=f.result(),g.result(); k=next((i for i in range(min(len(a),len(b))) if a[i]!=b[i]),min(len(a),len(b)))
        print(p,'答え同じ' if x==y else '答え違う',x,y,'| 行',k,len(a),len(b),'|',a[k][:150] if k<len(a) else '','|',b[k][:150] if k<len(b) else '',flush=True)
