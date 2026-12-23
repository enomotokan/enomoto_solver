import gzip,re,sys,glob,collections,os
MODE=os.environ.get('MODE','fin')
SUB=re.compile(r"sub-MIP: (\d+) free columns of (\d+), status (\w+), nodes (\d+), objective (Some\(([^)]*)\)|None).*?, ([\d.]+)s, .*TICKS cpu ([\d.]+)")
RINSF=re.compile(r"RINS \(HiGHS fill\): fixing rate ([\d.]+) from agreeing columns, ([\d.]+) after fill \((\d+) free integer columns\)")
RRC=re.compile(r"root reduced cost: (\d+) lurking bounds, fixing rate ([\d.]+), free columns ([\d.]+)")
LFS=re.compile(r"LP face: only (\d+) of (\d+) integer columns fixed")
LFR=re.compile(r"LP face: (\d+) of (\d+) integer columns fixed, found (\w+)")
def run(f):
    recs=[];out=[];pend=None;ns=collections.Counter()
    L=gzip.open(f,'rt',errors='replace').read().split('\n')
    for l in L:
        m=SUB.search(l)
        if m:
            fr,n,st=int(m[1]),int(m[2]),m[3];ns[n]+=1
            if pend and pend[0]=='rins': out.append(('rins','run',pend[1],pend[2],len(recs)));pend=None
            recs.append((fr,n,st,m[6] is not None,float(m[7]),float(m[8])));continue
        m=RINSF.search(l)
        if m: pend=('rins',float(m[2]),int(m[3]));continue
        if 'RINS skipped' in l and pend: out.append(('rins','skip',pend[1],pend[2],len(recs)));pend=None;continue
        m=RRC.search(l)
        if m: out.append(('rrc','skip' if float(m[2])<0.3 else 'run',float(m[2]),float(m[3]),len(recs)));continue
        m=LFS.search(l)
        if m: out.append(('lpf','skip',int(m[1])/int(m[2]),int(m[1]),len(recs)));continue
        m=LFR.search(l)
        if m: out.append(('lpf','run',int(m[1])/int(m[2]),int(m[1]),len(recs)));continue
    n=ns.most_common(1)[0][0] if ns else None
    return recs,out,n
tot=collections.Counter();ex=[]
for pat in sys.argv[1:]:
  for f in sorted(glob.glob(pat)):
    recs,out,n=run(f)
    if n is None: 
        for k,d,*_ in out: tot[(k,d,'nolog')]+=1
        continue
    for k,d,fr,x,i in out:
        if k=='rins': size=n-fr*x   # 上から抑えた見積もり
        elif k=='rrc': size=x*n
        else: size=n-x
        prev=recs[:i]
        fin=[r for r in prev if (r[2] in('Optimal','Infeasible') or (r[3] and MODE=='imp')) and r[0]>=size and r[1]==n]
        lim=[r for r in prev if r[2] in('TimeLimit','NodeLimit') and not r[3] and r[0]<=size and r[1]==n]
        tot[(k,d)]+=1
        if d=='skip' and fin: tot[(k,'skip->run')]+=1; ex.append((f.split('/')[-1],k,d,round(fr,2),int(size),len(prev),[(r[0],r[2],r[4]) for r in fin[:2]]))
        if d=='run' and lim: tot[(k,'run->skip')]+=1; ex.append((f.split('/')[-1],k,d,round(fr,2),int(size),len(prev),[(r[0],r[2],r[4]) for r in lim[:2]]))
for k in sorted(tot): print(k,tot[k])
for e in ex[:60]: print(e)
