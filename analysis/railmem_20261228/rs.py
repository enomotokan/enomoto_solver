import os,subprocess,sys,time,threading
prob,ver,T,tl,out=sys.argv[1:6]; P='/home/user/es_v/'+ver
e={k:v for k,v in os.environ.items() if not k.startswith('ENOMOTO_')}; e.update(PYTHONPATH=P+'/python',OPENBLAS_NUM_THREADS='1',ENOMOTO_MIP_LOG='1',ENOMOTO_T_MIP_SEED='1',**dict(x.split('=',1) for x in sys.argv[6:]))
t0=time.time(); q=subprocess.Popen([sys.executable,P+'/scripts/run_miplib_benchmark.py','--worker-ours',f'/home/user/enomoto_solver/.miplib_cache/{prob}.mps','--time-limit',tl,'--threads',T],env=e,stderr=subprocess.PIPE,stdout=subprocess.PIPE,cwd='/',text=True)
L=[]
def samp():
    pk=0; last=0
    while q.poll() is None:
        try:
            d=dict(l.split(':',1) for l in open(f'/proc/{q.pid}/status')); r=int(d['VmRSS'].split()[0])/1024; h=int(d['VmHWM'].split()[0])/1024
        except Exception: break
        t=time.time()-t0
        if h>pk+15 or t-last>4: L.append((t,f'### RSS {r:.0f} 最大 {h:.0f} 糸 {d["Threads"].strip()}\n')); pk=max(pk,h); last=t
        time.sleep(0.05)
th=threading.Thread(target=samp); th.start()
for l in q.stderr: L.append((time.time()-t0,l))
th.join(); r=q.stdout.read(); L.sort(key=lambda x:x[0]); open(out,'w').writelines(f'{t:7.2f} {l[:230].rstrip()}\n' for t,l in L)
print(prob,ver,T,sys.argv[6:],round(time.time()-t0,1),r.strip()[-200:],[l for t,l in L if '最大' in l][-1].strip())
