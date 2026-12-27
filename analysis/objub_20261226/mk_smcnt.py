import glob,gzip,re,collections,os
os.chdir('/home/user/enomoto_solver/analysis/removeC_20261224/logs')
D=collections.defaultdict(lambda:[0,0,0]); tags=collections.Counter()
for f in glob.glob('*.log.gz'):
    m=re.match(r'(.+?)_(\d+)[tT]_(.+)_s(\d+)\.log',f)
    if not m: continue
    try: s=gzip.open(f,'rt',errors='replace').read()
    except Exception: continue
    n=len(re.findall('start solution is not feasible in the presolved',s)); r=len(re.findall(r'^MIP: restart \d+ \(',s,re.M))
    d=D[m[3],m[2]+'T']; d[0]+=1; d[1]+=n>0; d[2]+=r>0
    tags[m[1]]+=1
print(tags.most_common(60))
x=[(k,v) for k,v in D.items() if v[1]]; x.sort(key=lambda a:(a[0][1],-a[1][1]/a[1][0]))
print(len(x),'組 / 再スタートのある組',sum(v[2]>0 for v in D.values()),'/ 全',len(D))
for k,v in x: print(k[0],k[1],f'{v[1]}/{v[0]}',end='; ')

import json
P=sorted({re.sub('_+q\d$','',k[0]) for k,v in x})
J=[[p,1,60,'smcnt_%dT'%t,{'ENOMOTO_MIP_STARTMAP':'1','THREADS':str(t)}] for t in (1,4) for p in P]
for t in (1,4): json.dump([j for j in J if j[4]['THREADS']==str(t)],open(f'/home/user/enomoto_solver/analysis/objub_20261226/jobs_smcnt{t}.json','w'))
print('\n',len(P),len(J))
