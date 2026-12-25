import gzip,re,collections,os
os.chdir('/home/user/enomoto_solver/analysis')
R=collections.defaultdict(list); nf=0; none=0
for l in open('/tmp/claude-0/s/987882697773/scratchpad/locks_hits.txt'):
    f=l.split(None,1)[1].strip()
    try: t=(gzip.open if f.endswith('.gz') else open)(f,'rt',errors='replace')
    except: continue
    prev=None; nf+=1; hit=False
    for s in t:
        m=re.search(r'new incumbent (\S+) at node (\d+) \(([\d.]+)s\) \[([^\]]*)\]',s)
        if not m: 
            if 'solve_mip ends' in s: prev=None
            continue
        try:z=float(m[1])
        except: continue
        if re.match(r'(locks|clique|vbounds)',m[4]):
            if prev is not None and int(m[2])<=1: R[f].append((prev[0],z,float(m[3]),m[4],prev[1])); hit=True
        prev=(z,m[4])
    none+=not hit
print('files',nf,'暫定解なしの回だけ',none)
P=collections.defaultdict(list)
import glob
names=set(l.strip() for l in os.popen("ls /home/user/mps_bench /home/user/enomoto_solver/.miplib_cache | sed 's/\\.mps.*//'"))|{'tbfp-network'}
names=sorted((n for n in names if len(n)>2),key=len,reverse=True)
for f,v in R.items():
    b=os.path.basename(f); p=next((n for n in names if n in b),b)
    for a,z,t,k,pk in v: P[p].append((abs(a-z)/max(1,abs(a),abs(z)),a,z,t,k,pk,f))
for p,v in sorted(P.items(),key=lambda x:-max(y[0] for y in x[1])):
    v.sort(reverse=True); g,a,z,t,k,pk,f=v[0]; print(f'{p}: {len(v)} 回 / 最大 {100*g:.1f}% {a:g}->{z:g} {t}s [{k}] 前 [{pk}] {f}')
