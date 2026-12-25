import subprocess,os,sys,re,collections
S='/tmp/claude-0/s/646460386404/scratchpad/pl4/'; W='/home/user/enomoto_solver/'
v,p,k=sys.argv[1],sys.argv[2],int(sys.argv[3]); ex=dict(a.split('=',1) for a in sys.argv[4:])
ps=[]
for i in range(k):
    env={a:b for a,b in os.environ.items() if not a.startswith('ENOMOTO_')}; env.update(PYTHONPATH=f'/home/user/es_ab/{v}/python',OPENBLAS_NUM_THREADS='1',ENOMOTO_T_MIP_SEED='1',ENOMOTO_MIP_LOG='1',**ex)
    ps.append(subprocess.Popen([sys.executable,W+'scripts/run_miplib_benchmark.py','--worker-ours',W+f'.miplib_cache/{p}.mps','--time-limit','250','--threads','1'],env=env,stdout=open(S+f'{p}{i}.out','w'),stderr=open(S+f'{p}{i}.err','w')))
for q in ps: q.wait()
g=collections.defaultdict(list)
for i in range(k):
    m=re.search(r'"nodes": (\d+)',open(S+f'{p}{i}.out').read()); g[m.group(1)].append(i)
print(dict(g))
