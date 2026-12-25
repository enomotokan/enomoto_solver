"""§9.4 の Netlib の反復数・前処理後の大きさ・目的値を腕で比べる (秒は使わない): python3 lp_netiter.py → res_lp_netiter.json。作業木は /home/user/es_n8。"""
import sys,os,re,subprocess,json
from pathlib import Path
H="import sys\nfrom pathlib import Path\nsys.path.insert(0,'/home/user/es_n8/scripts')\nfrom run_mittelmann_benchmark import _read_our_model_compat as rd\nfrom enomoto_solver import benchmark_highs as bh\nfor p in sorted(Path('/home/user/enomoto_solver/.netlib_cache/mps').glob('*.mps')):\n    print('@@'+p.stem,file=sys.stderr,flush=True); o=rd(bh,p)[0].solve(lp_solver='simplex',threads=1); print('OBJ',repr(o.get('objective')),file=sys.stderr,flush=True)"
R={}
for a,v in {"def":"","all":"b3,b4,b9","lrow0":"lrow0","lrow1":"lrow1"}.items():
    e={k:x for k,x in os.environ.items() if not k.startswith('ENOMOTO_')}; e.update(OPENBLAS_NUM_THREADS='1',RAYON_NUM_THREADS='1',PYTHONPATH='/home/user/es_n8/python',ENOMOTO_PROF_PHASES_EXT='1',ENOMOTO_DEBUG_PRESOLVE_SIZE='1')
    if v: e['ENOMOTO_MIP_NOCONST']=v
    s=subprocess.run([sys.executable,'-c',H],env=e,capture_output=True,text=True,cwd='/').stderr
    for b in s.split('@@')[1:]: R.setdefault(b.split('\n')[0],{})[a]=(re.findall(r'iters=(\d+)',b),re.findall(r'PRESOLVE_SIZE .*',b),re.findall('OBJ .*',b))
for a in('all','lrow0','lrow1'): print(a,len(R),'違う:',{p:(r['def'],r[a]) for p,r in R.items() if r[a]!=r['def']} or 'なし')
json.dump({p:{a:{"iters":x[0],"size":x[1],"obj":x[2]} for a,x in r.items()} for p,r in R.items()},open('/home/user/enomoto_solver/analysis/noconst_20261224/res_lp_netiter.json','w'))
