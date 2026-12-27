"""解のない広い係数の問題を今まで通り閉じられるか: infw.py 件数 種の始め。lp_fuzz_wide の MIP の最適値 z (当方 1T、確かめが厳しい札 2) に、目的の行 `c x <= z - d` を足した問題を解く。
d は |z| の 1e-2・1e-4 倍 (最低 0.01)。正しい答えは「実行不能」。HiGHS も実行不能と言った問題だけを数える。種ごとに 札 1 と 2 の状態・秒"""
import os,sys,time
F='/home/user/enomoto_solver/scripts/lp_fuzz_wide.py'; g={'__name__':'x','__file__':F}; exec(compile(open(F).read(),F,'exec'),g)
import subprocess,json
N,st=int(sys.argv[1]),int(sys.argv[2]); T=os.environ.get('ENOMOTO_MIP_THREADS','1')
if len(sys.argv)>3:   # 子: 札は環境変数で受ける
    for l in open(sys.argv[3]):
        s,k,p=json.loads(l); p[4]=[([(j,v) for j,v in r],a,b) for r,a,b in p[4]]; t=time.time(); r=g['ours'](p); print('R',s,k,r[0],round(time.time()-t,2),r[1],flush=True)
    sys.exit()
fn=f'{os.environ["TMPD"]}/infw_{T}_{st}.jsonl'; ref={}
with open(fn,'w') as o:
    for s in range(st,st+N):
        p=g['gen'](s,True); os.environ['ENOMOTO_MIP_THREADS']='1'
        r=g['ours'](p)
        if r[0]!='optimal': continue
        for k in (1e-2,1e-4):
            d=max(0.01,k*abs(r[1])); q=[*p[:4],p[4]+[([(j,v) for j,v in enumerate(p[3]) if v],-g['inf'],r[1]-d)]]
            h=g['highs'](q,False); ref[s,k]='なし' if h is None else round(h,4)
            o.write(json.dumps([s,k,q])+'\n')
res={}
for v in '12':
    e=dict(os.environ,ENOMOTO_MIP_THREADS=T,ENOMOTO_T_MIP_NODEINF=v); out=subprocess.run([sys.executable,__file__,'0','0',fn],env=e,capture_output=True,text=True,errors='replace').stdout
    for l in out.splitlines():
        if l.startswith('R '): _,s,k,a,t,z=l.split(); res.setdefault((int(s),float(k)),{})[v]=(a,float(t),z)
os.remove(fn)
for q,r in sorted(res.items()): print('INF',*q,'HiGHS',ref[q],*(x for v in '12' for x in r.get(v,('途中',0,None))),flush=True)
print('done',st)
