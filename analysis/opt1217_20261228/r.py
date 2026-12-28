import subprocess,sys,json,os
P='/home/user/es_v/'+os.environ.get('V','objcol6'); C='/home/user/enomoto_solver/.miplib_cache/'
def run(p,s,t,env,tl=60):
    e={k:v for k,v in os.environ.items() if not k.startswith('ENOMOTO_')}; e.update(PYTHONPATH=P+'/python',OPENBLAS_NUM_THREADS='1',ENOMOTO_T_MIP_SEED=str(s),ENOMOTO_MIP_THREADS=str(t),**env)
    o=subprocess.run([sys.executable,P+'/scripts/run_miplib_benchmark.py','--worker-ours',p if '/' in p else C+p+'.mps','--time-limit',str(tl),'--threads',str(t)],env=e,capture_output=True,text=True,cwd='/').stdout
    return json.loads([l for l in o.splitlines() if l.startswith('{')][-1])
if __name__=='__main__':
    arms=dict(a.split(':',1) for a in sys.argv[2:]); 
    for p in sys.argv[1].split(','):
        for t in (1,4):
            for s in (1,2,3):
                L=[]
                for n,a in arms.items():
                    r=run(p,s,t,dict(x.split('=') for x in a.split(',') if x)); L.append(f"{n} {r['time']:.2f}s {r['nodes']} 根 {r['root_bound']:.4g} {r['status'][:4]} {r['objective']}")
                print(p,f't{t} s{s}',' | '.join(L),flush=True)
