"""乱数の箱詰め (gen2.py と同じ作り、品目 24〜44) で、直しの前 (ENOMOTO_MIP_ORBHIDE=0) と後の答えを比べる。
PKG=<置き場> python3 orbhide_rnd.py 種の範囲(1-100) スレッド[,スレッド] 秒 出力.jsonl [モード,…]。FFD の数が下限より多い問題だけ。
真の値は、下限か、HiGHS か、食い違ったときの良い方の解 (どの解も実行可能なので、大きい値の「最適」は誤り) で決める。"""
import json,os,random,subprocess,sys
from pathlib import Path
D=Path(__file__).resolve().parent;R=[(.2,.65),(.1,.5),(.05,.35),(.25,.5)];pkg=os.environ['PKG'];T=Path(os.environ.get('TMPDIR','/tmp'))/'orbrnd';T.mkdir(exist_ok=True)
a,b=map(int,sys.argv[1].split('-'));nts=[int(v) for v in sys.argv[2].split(',')];tl=float(sys.argv[3]);out=sys.argv[4];modes=(sys.argv[5] if len(sys.argv)>5 else '1,0').split(',')
e0={k:v for k,v in os.environ.items() if not k.startswith('ENOMOTO_')};e0.update(OPENBLAS_NUM_THREADS='1',PYTHONPATH=pkg,ENOMOTO_MIP_LOG='1')
bad=0;n=0
for sd in range(a,b+1):
    g=random.Random(90000+sd);k=g.randint(24,44);cap=g.choice([10000,30000,100000]);lo,hi=R[sd%4];s=[g.randint(int(lo*cap),int(hi*cap)) for _ in range(k)];load=[]
    for x in sorted(s,reverse=True):
        q=next((q for q,l in enumerate(load) if l+x<=cap),None)
        if q is None: load.append(x)
        else: load[q]+=x
    lb=-(-sum(s)//cap);m=len(load)
    if m<=lb: continue
    n+=1;L=['NAME r','ROWS',' N obj']+[f' E i{i}' for i in range(k)]+[f' L b{q}' for q in range(m)]+['COLUMNS'," M1 'MARKER' 'INTORG'"]
    L+=[f' y{q} obj 1 b{q} {-cap}' for q in range(m)]+[f' x{i}_{q} i{i} 1 b{q} {s[i]}' for i in range(k) for q in range(m)]
    L+=[" M2 'MARKER' 'INTEND'",'RHS']+[f' RHS i{i} 1' for i in range(k)]+['BOUNDS']+[f' BV BND y{q}' for q in range(m)]+[f' BV BND x{i}_{q}' for i in range(k) for q in range(m)]+['ENDATA']
    f=T/f'r{sd}.mps';f.write_text('\n'.join(L)+'\n');res=[]
    for nt in nts:
        for mo in modes:
            p=subprocess.run([sys.executable,str(D.parents[1]/'scripts/run_miplib_benchmark.py'),'--worker-ours',str(f),'--time-limit',str(tl),'--threads',str(nt)],env={**e0,'ENOMOTO_MIP_THREADS':str(nt),'ENOMOTO_MIP_ORBHIDE':mo,'ENOMOTO_T_MIP_SEED':'1'},capture_output=True,text=True,cwd='/')
            r=json.loads([l for l in p.stdout.splitlines() if l.startswith('{')][-1]);res.append(dict(seed=sd,items=k,lb=lb,ffd=m,nt=nt,mode=mo,status=r['status'],obj=r.get('objective'),bound=r.get('bound'),nodes=r.get('nodes'),time=round(r['time'],2),restarts=p.stderr.count('MIP: restart 1 ('),hide=p.stderr.count('ORBHIDE:')))
    best=min((r['obj'] for r in res if r['obj'] is not None),default=None)
    for r in res:
        r['wrong']=r['status']=='optimal' and r['obj']>best+.5;bad+=r['wrong']
        with open(out,'a') as h: h.write(json.dumps(r)+'\n')
    print(sd,k,lb,m,[(r['nt'],r['mode'],r['status'][:3],r['obj'],r['nodes'],r['time'],'再' if r['restarts'] else '','消' if r['hide'] else '','誤り' if r['wrong'] else '') for r in res],flush=True)
print('問題',n,'誤り',bad)
