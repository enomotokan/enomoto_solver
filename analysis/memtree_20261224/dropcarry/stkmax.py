"""stkmax.py 版 スレッド 種 秒 "環境" 問題..: スレッドのスタック (2 MB の割り当て) の実メモリの最大と、再スタートの回数・終わり方"""
import os, re, subprocess, sys, time
S='/tmp/claude-0/s/646460386404/scratchpad'; v,th,seed,tl,e=sys.argv[1:6]
SZ=os.environ.get('STK','2048').split(',')
for f in sys.argv[6:]:
    env={k:x for k,x in os.environ.items() if not k.startswith('ENOMOTO_')}
    env.update(OPENBLAS_NUM_THREADS='1',ENOMOTO_MIP_THREADS=th,ENOMOTO_T_MIP_SEED=seed,ENOMOTO_MIP_LOG='1',PYTHONPATH=f'/home/user/es_ab/{v}/python',**dict(k.split('=',1) for k in e.split()))
    lg=open(f'{S}/stk.log','wb'); p=subprocess.Popen(['nice','-n','19','python3',f'{S}/mftool/run.py','--one',f,tl,th,f'{S}/stk.json'],env=env,stdout=lg,stderr=lg); mx=0
    while p.poll() is None:
        try:
            pv=None
            for m in re.finditer(r'^([0-9a-f]+)-([0-9a-f]+) (\S+) \S+ \S+ (\d+)[^\n]*\n(?:(?![0-9a-f]+-)[^\n]*\n)*',open(f'/proc/{p.pid}/smaps').read(),re.M):
                lo,hi=int(m[1],16),int(m[2],16)
                if m[3].startswith('rw') and str((hi-lo)//1024) in SZ and pv and pv[1]==lo and pv[2].startswith('---') and pv[1]-pv[0]==4096:
                    mx=max(mx,int(re.search(r'Rss: +(\d+)',m[0])[1]))
                pv=(lo,hi,m[3])
        except OSError: pass
        time.sleep(.03)
    L=open(f'{S}/stk.log','rb').read(); r=[int(x) for x in re.findall(rb'MIP: restart (\d+) \(',L)]
    print(os.path.basename(f),'スタック最大',mx,'KB 再スタート',max(r,default=0),'rc',p.returncode,flush=True)
