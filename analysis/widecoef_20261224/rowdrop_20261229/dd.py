import os,re,subprocess,sys,json
S='/tmp/claude-0/s/690987479085/scratchpad/'; seed=sys.argv[1]; badv=float(sys.argv[2])
T=[l.strip() for l in open(S+'bf/tun.txt')]; old=subprocess.run(['grep','-rhoE','ENOMOTO_T_[A-Z0-9_]+',S+'rel39chk/src'],capture_output=True,text=True).stdout.split(); new=[t for t in T if t not in set(old)]
W=S+'wtn/analysis/midfuzz_20261225/wone2.py'
def bad(ts):
    try: r=subprocess.run([sys.executable,W,'small',seed],env=dict(os.environ,**{t:'0' for t in ts}),capture_output=True,text=True,timeout=30)
    except subprocess.TimeoutExpired: return False
    l=[json.loads(x) for x in r.stdout.split('\n') if x.startswith('{')]
    return bool(l) and l[-1]['obj'] is not None and abs(l[-1]['obj']-badv)<1e-3
print('0.3.9 にない札',len(new)); print('全部切って誤るか',bad(new))
if bad(new):
    c=new; n=2
    while len(c)>=2:
        k=max(1,len(c)//n); P=[c[i:i+k] for i in range(0,len(c),k)]
        for p in P:
            q=[t for t in c if t not in p]
            if bad(q): c=q; n=max(n-1,2); break
        else:
            if n>=len(c): break
            n=min(len(c),2*n)
    print('最小の組',c)
else:
    print(new)
