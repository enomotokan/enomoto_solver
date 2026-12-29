import sys,glob,os,subprocess
S='/tmp/claude-0/s/690987479085/scratchpad/'; F=sorted(glob.glob(S+'wtq/tests/data/lp_bugs/*.txt'))
def run(f,lib,t):
    e=dict(os.environ,PYTHONPATH=S+lib+'/python')
    try: o=subprocess.run([sys.executable,S+'bf/k8.py',f,str(t)],env=e,capture_output=True,text=True,timeout=60).stdout.strip().splitlines()
    except subprocess.TimeoutExpired: return ['時間切れ','']
    q=o[-1].split() if o else ['?','?','?']; return q[1:3]
n=0
for f in F:
    for t in (1,4):
        a,b=run(f,'libJ',t),run(f,'libG3',t); n+=1
        try: same=a[0]==b[0] and (a[1]==b[1] or abs(float(a[1])-float(b[1]))<=1e-6*(1+abs(float(a[1]))))
        except (ValueError,IndexError): same=a==b
        if not same: print(os.path.basename(f),t,'0.3.9',a,'先端',b)
print(n,'件')
