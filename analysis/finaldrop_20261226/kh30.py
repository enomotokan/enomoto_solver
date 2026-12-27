import gzip,re,glob,os,json
L='/home/user/enomoto_solver/analysis/removeC_20261224/logs/'
runs=[({1:('fd0','fd1u')}.get(s,('fd13_0','fd13_1')),q,s) for s in(1,2,3) for q in ['']+['__q%d'%i for i in range(1,9)]]
runs+=[(('f15_0','f15_1'),q,1) for q in ['']+['__q%d'%i for i in range(1,9)]]
tot={0:[0]*5,1:[0]*5}
for t,q,s in runs:
  row=[]
  for v in(0,1):
    f=f'{L}{t[v]}_30n20b8{q}_s{s}.log.gz'
    if not os.path.exists(f): continue
    x=gzip.open(f,'rt',errors='replace').read()
    m=re.findall(r'k hist (\[[^\]]*\])',x); n=re.findall(r'node diag: nodes (\d+)',x)
    r=re.findall(r'infeasible (\d+) with objective reasoning used (\d+) / failed by it (\d+)',x)
    d=re.findall(r'r3 checks (\d+) effective (\d+)',x)
    if not m: row.append(None); continue
    h=json.loads(m[-1]); N=sum(h)
    row.append((int(n[-1]) if n else 0,N,round(h[0]/max(N,1),2),round(h[-1]/max(N,1),2),r[-1] if r else None,d[-1]if d else None))
    if N>=20:
        a=tot[v]; a[0]+=1; a[1]+=h[0]/N; a[2]+=h[-1]/N; a[3]+=int(r[-1][2])/max(int(r[-1][0]),1); a[4]+=int(d[-1][1])/max(int(d[-1][0]),1)
  print(t[0],q,s,row)
for v in(0,1): a=tot[v]; print(v,a[0],[round(z/a[0],3) for z in a[1:]],'(葉20以上の走の平均: k=0 の割合, k>=16 の割合, failed の割合, r3 の割合)')
