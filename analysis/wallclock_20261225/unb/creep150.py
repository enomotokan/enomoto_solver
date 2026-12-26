# 150 問を 1 問 1 プロセスで、LCGCREEP の切・入を続けて回す: python3 creep150.py <スレッド数> <出力> [作業木]
import subprocess,sys,os,time,json
R='/home/user/enomoto_solver/'; th=sys.argv[1]; B=(sys.argv[3] if len(sys.argv)>3 else R).rstrip('/') # B: 使う版の作業木
with open(sys.argv[2],'w') as f:
    for s in range(150):
        for a in ('01' if s%2 else '10'):
            t=time.time(); q=subprocess.Popen(['timeout','280','python3',R+'analysis/wallclock_20261225/unb/unb.py',th,str(s)],env=dict(os.environ,PYTHONPATH=B+'/python',ENOMOTO_MIP_LCGCREEP=a,OPENBLAS_NUM_THREADS='1'),stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True)
            o=q.stdout.read().split(); _,st,ru=os.wait4(q.pid,0)
            f.write(json.dumps(dict(s=s,a=a,th=th,st=' '.join(o[1:]),rc=st>>8,t=round(time.time()-t,2),mb=ru.ru_maxrss//1024))+'\n'); f.flush()
