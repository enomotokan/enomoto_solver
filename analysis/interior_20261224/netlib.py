"""Netlib を lp_solver="interior" で解く。nl2.py <版の置き場,...> <回数> <問題,... か all> <出力>。同じ問題を版の順に交互、1T・60 秒"""
import sys,time,json,subprocess,os,highspy
from pathlib import Path
D=Path('/home/user/enomoto_solver/.netlib_cache/mps')
if sys.argv[1]=='one':
    sys.path.insert(0,sys.argv[2]+'/scripts'); import run_miplib_benchmark as rb; from enomoto_solver import benchmark_highs as bh
    m=rb._read_our_model_compat(bh,D/sys.argv[3])[0]
    t=time.perf_counter(); r=m.solve(lp_solver='interior',time_limit=60.0,threads=1,log=False) if 'log' in (m.solve.__text_signature__ or '') else m.solve(lp_solver='interior',time_limit=60.0,threads=1)
    r=r if isinstance(r,dict) else eval(str(r)); print('NL'+json.dumps([r['status'],r['objective'],time.perf_counter()-t])); sys.exit()
vs=sys.argv[1].split(','); P=sorted(p.name for p in D.iterdir()) if sys.argv[3]=='all' else [p+'.mps' for p in sys.argv[3].split(',')]
with open(sys.argv[4],'w') as f:
    for p in P:
        h=highspy.Highs(); h.setOptionValue('output_flag',False); h.readModel(str(D/p)); h.run(); ref=[h.modelStatusToString(h.getModelStatus()),h.getInfo().objective_function_value]
        for k in range(int(sys.argv[2])):
            for v in (vs if k%2==0 else vs[::-1]):
                e=dict(os.environ,PYTHONPATH=v+'/python',OPENBLAS_NUM_THREADS='1',ENOMOTO_DEBUG_IPM='1')
                q=subprocess.run([sys.executable,sys.argv[0],'one',v,p],env=e,capture_output=True,text=True)
                o=next((json.loads(l[2:]) for l in q.stdout.splitlines() if l.startswith('NL')),['crash',None,0])
                f.write(json.dumps([p[:-4],v.split('/')[-1],*o,'no conclusion' in q.stderr+q.stdout,*ref])+'\n'); f.flush()
