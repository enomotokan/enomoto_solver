import json,os,subprocess,sys,re,collections
W='/home/user/enomoto_solver'
for n,th in (('mzzv42z',1),('mzzv42z',4),('10teams',1),('ns1116954',4),('cvs16r128-89',1)):
  for a in('def','root'):
    e={k:v for k,v in os.environ.items() if not k.startswith('ENOMOTO_')}
    e.update(OPENBLAS_NUM_THREADS='1',ENOMOTO_MIP_LOG='1',ENOMOTO_T_MIP_SEED='1',ENOMOTO_DEBUG_LU_TINYCNT='1')
    if a=='root':e['ENOMOTO_LU_TINY_ROOT']='1'
    t=subprocess.run([sys.executable,W+'/scripts/run_miplib_benchmark.py','--worker-ours',f'{W}/.miplib_cache/{n}.mps','--time-limit','40','--threads',str(th)],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,env=e).stdout.decode(errors='replace')
    C=collections.Counter();first=[]
    for i,x in enumerate(re.findall(r'LUTINY ([\d ]+) root (\d)',t)):
        C[x[1]]+=1
        if x[1]=='1':first.append((i,x[0]))
    r=json.loads([l for l in t.splitlines() if l.startswith('{"status"')][-1])
    print(n,th,a,dict(C),first[:3],r['status'],r['objective'],r['nodes'],round(r['root_lp_time'],2),round(r['time'],1),re.findall(r'root LP [\d.e+-]+ \(\d+ iters',t)[:1],flush=True)
