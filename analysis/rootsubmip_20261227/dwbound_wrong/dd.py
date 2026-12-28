import subprocess,re,os
S="/tmp/claude-0/s/453630643649/scratchpad";B="target/release/build/enomoto_core/d8d230c330bd08e8/out/_core-d8d230c330bd08e8";D=S+"/bug/dmp/"
z=[float(x) for x in open(S+"/bug/opt.txt")]
def bad(seq,t=None,env={}):
    t=seq[-1]
    e=dict(os.environ,DWFILES=",".join(f"{D}p{i}.txt" for i in seq),LD_LIBRARY_PATH="/usr/local/lib",OPENBLAS_NUM_THREADS="1",**env)
    r=subprocess.run([B,"diag_price_files","--ignored","--nocapture"],env=e,capture_output=True,text=True)
    L=[l for l in (r.stderr+r.stdout).splitlines() if f"p{t}.txt gap 0.005 pre true" in l]
    o=float(re.search(r"Some\((\S+)\)",L[-1])[1]); return o>z[t]+1e-3
if __name__=="__main__":
    for t in (212,233,239):
        s=list(range(t+1));print(t,"full",bad(s))
        pre=s[:-1];n=2
        while len(pre)>=2:
            c=max(1,len(pre)//n);ch=[pre[i:i+c] for i in range(0,len(pre),c)];ok=False
            for k in range(len(ch)):
                q=[x for j,x in enumerate(ch) if j!=k for x in x]
                if bad(q+[t]): pre=q;n=max(n-1,2);ok=True;break
            if not ok:
                if c==1: break
                n=min(len(pre),2*n)
        print(t,"min prefix",pre)
