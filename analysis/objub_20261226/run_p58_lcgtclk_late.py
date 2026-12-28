# P58 4T: LATE=0/1 を元の並び・q1・q2 で直列に。先後は対ごとに入れ替え。push の後に始める (版は push した HEAD のビルド pkgw)
import subprocess,os,json,glob,re,sys,time
S='/tmp/claude-0/s/791432708103/scratchpad'; R='/home/user/enomoto_solver'; out=S+'/w28/res.jsonl'
done={(d['n'],d['q'],d['k']) for d in map(json.loads,open(out))} if os.path.exists(out) else set()
ns=open(S+'/p58.lst').read().split(); i=0
os.makedirs(S+'/w28/l',exist_ok=True)
for q in ('','-q1','-q2'):
    for n in ns:
        i+=1; f=f'{S}/hp/{n}{q}.mps' if q else sorted(glob.glob(f'{R}/.miplib_cache/{n}.mps*'))[0]
        for k in ((0,1) if i%2 else (1,0)):
            if (n,q,k) in done: continue
            if os.path.exists(S+'/w28/stop'): sys.exit()
            e={a:b for a,b in os.environ.items() if not a.startswith('ENOMOTO_')}
            e.update(PYTHONPATH=S+'/pkgw',OPENBLAS_NUM_THREADS='1',ENOMOTO_MIP_THREADS='4',ENOMOTO_MIP_LOG='1',ENOMOTO_MIP_LCGMEM='1',ENOMOTO_T_MIP_SEED='1',ENOMOTO_T_MIP_LCGTCLK_LATE=str(k))
            L=f'{S}/w28/l/{n}{q}.{k}.log'
            with open(L,'w') as o: p=subprocess.Popen(['python3',R+'/analysis/sumfold_20261225/bounds.py','--one',f,'300','0'],env=e,stdout=o,stderr=o); _,_,ru=os.wait4(p.pid,0)
            t=open(L,errors='replace').read(); m=re.findall(r'^\{"sense.*$',t,re.M); g=re.findall(r'LCGTHREAD: (\{.*?\})\n',t)
            open(out,'a').write(json.dumps(dict(n=n,q=q,k=k,r=json.loads(m[-1]) if m else None,mb=ru.ru_maxrss//1024,neg=t.count('a round began before'),lcg=[re.findall(r'"(?:lcg_secs|rounds|learned|tree_clauses)": ([\d.]+)',x) for x in g]))+'\n')
open(S+'/w28/done','w').write('x')
