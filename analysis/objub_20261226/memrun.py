# memrun.py <作業木> <問題> <種> <秒> <出力> [環境変数=値 ...]: 4T で 1 本。ログの行ごとに、その時点の子の実メモリ (MB) を頭に付ける
import sys,os,subprocess,threading,time
wt,p,s,tl,out=sys.argv[1:6]
e={k:v for k,v in os.environ.items() if not k.startswith('ENOMOTO_')}
e.update(OPENBLAS_NUM_THREADS='1',PYTHONPATH=wt+'/python',ENOMOTO_MIP_LOG='1',ENOMOTO_T_MIP_SEED=s,ENOMOTO_MIP_THREADS='4',**dict(a.split('=',1) for a in sys.argv[6:]))
q=subprocess.Popen([sys.executable,wt+'/scripts/run_miplib_benchmark.py','--worker-ours',f'/home/user/enomoto_solver/.miplib_cache/{p}.mps','--time-limit',tl,'--threads','4'],env=e,cwd='/',stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
cur=[0];pk=[(0,0)];t0=time.time();ser=[]
def smp():
    while q.poll() is None:
        try: v=int(open(f'/proc/{q.pid}/statm').read().split()[1])//256
        except Exception: break
        cur[0]=v; ser.append((time.time()-t0,v)); time.sleep(.02)
threading.Thread(target=smp,daemon=True).start()
with open(out,'w') as f:
    for l in q.stderr: f.write(f'{time.time()-t0:7.2f}s {cur[0]:5d}MB {l}')
print(p,s,sys.argv[6:],'peak',max(ser,key=lambda a:a[1]),q.stdout.read()[-420:])
