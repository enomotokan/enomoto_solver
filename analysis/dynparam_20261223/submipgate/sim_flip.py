# 締める側 (run->skip) の反事実: 飛ばすことになるサブ MIP の結果と手間
import gzip,re,sys,glob,collections
SUB=re.compile(r"sub-MIP: (\d+) free columns of (\d+), status (\w+), nodes (\d+), objective (Some\(([^)]*)\)|None).*?, ([\d.]+)s, .*TICKS cpu ([\d.]+)")
RINSF=re.compile(r"RINS \(HiGHS fill\): fixing rate ([\d.]+) from agreeing columns, ([\d.]+) after fill \((\d+) free integer columns\)")
LFR=re.compile(r"LP face: (\d+) of (\d+) integer columns fixed, found (\w+)")
RRC=re.compile(r"root reduced cost: (\d+) lurking bounds, fixing rate ([\d.]+), free columns ([\d.]+)")
HR=re.compile(r"root heuristic (RINS|root reduced cost|LP face): (\w+) \(([\d.]+)s\)")
agg=collections.Counter()
for pat in sys.argv[1:]:
  for f in sorted(glob.glob(pat)):
    L=gzip.open(f,'rt',errors='replace').read().split('\n')
    recs=[];cur=None;ns=collections.Counter()
    for l in L:
        m=SUB.search(l)
        if m:
            r=(int(m[1]),int(m[2]),m[3],m[6] is not None,float(m[8]))
            ns[r[1]]+=1
            if cur and cur.get('sub') is None: cur['sub']=r
            recs.append(r);continue
        m=RINSF.search(l)
        if m: cur={'k':'rins','fr':float(m[2]),'i':len(recs)};continue
        m=RRC.search(l)
        if m: cur={'k':'rrc','fr':float(m[2]),'i':len(recs)};continue
        m=LFR.search(l)
        if m and recs:
            s_=recs[-1];n=s_[1];prev=[r for r in recs[:-1] if r[1]==n]
            lim=[r for r in prev if r[2] in('TimeLimit','NodeLimit') and not r[3] and r[0]<=s_[0]]
            if lim:
                found=m[3]=='true'
                agg[('lpf','flip',found)]+=1; agg[('lpf','sec')]+=s_[4]
                print(f.split('/')[-1][:-7],'lpf','found' if found else 'none',s_[0],s_[2],round(s_[4],2),'prev-lim',lim[0][0],lim[0][2])
            cur=None;continue
        m=HR.search(l)
        if m and cur:
            k={'RINS':'rins','root reduced cost':'rrc','LP face':'lpf'}[m[1]]
            s=cur.get('sub')
            if s and cur['k']==k:
                n=s[1];prev=[r for r in recs[:cur['i']] if r[1]==n]
                if k=='lpf':
                    prev=[r for r in recs[:recs.index(s)] if r[1]==n]
                lim=[r for r in prev if r[2] in('TimeLimit','NodeLimit') and not r[3] and r[0]<=s[0]]
                if lim:
                    found=m[2]=='found'
                    agg[(k,'flip',found)]+=1; agg[(k,'sec')]+=s[4]
                    print(f.split('/')[-1][:-7],k,'found' if found else 'none',s[0],s[2],round(s[4],2),'prev-lim',lim[0][0],lim[0][2])
            cur=None
for k in sorted(agg,key=str): print(k,agg[k])
