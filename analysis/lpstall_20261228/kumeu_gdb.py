# kumeu 1T: ログに時刻をつけ、100 秒から 15 秒おきに主のスレッドの場所を gdb で取る
import subprocess,sys,time,os,threading
S='/tmp/claude-0/s/791432708103/scratchpad'; tag,arm,lim=sys.argv[1],sys.argv[2],sys.argv[3]
env={a:b for a,b in os.environ.items() if not a.startswith('ENOMOTO_')}
env.update(PYTHONPATH=S+'/pkgx',OPENBLAS_NUM_THREADS='1',ENOMOTO_MIP_THREADS='1',ENOMOTO_MIP_LOG='1',ENOMOTO_T_MIP_SEED='1',ENOMOTO_MIP_DIAG_LCGB='1')
if arm!='def': env['ENOMOTO_MIP_LPCUT']=arm
p=subprocess.Popen(['python3','/home/user/enomoto_solver/scripts/run_miplib_benchmark.py','--worker-ours',S+'/hn/neos-3656078-kumeu.mps','--time-limit',lim,'--threads','1'],env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
t0=time.time(); o=open(f'{S}/w29/{tag}.log','w')
def rd():
    for l in p.stdout: o.write(f'{time.time()-t0:.2f} '+l.decode(errors='replace')); o.flush()
th=threading.Thread(target=rd); th.start(); nx=100
while p.poll() is None:
    if time.time()-t0>=nx:
        nx+=15
        g=subprocess.run(['gdb','-p',str(p.pid),'-batch','-ex','thread apply all bt 45'],capture_output=True,text=True).stdout
        open(f'{S}/w29/{tag}.bt','a').write(f'== t {time.time()-t0:.1f}\n'+'\n'.join(l[:200] for l in g.splitlines() if l.startswith(('#','Thread')))+'\n')
    time.sleep(.5)
th.join()
