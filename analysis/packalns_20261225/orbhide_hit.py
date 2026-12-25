"""手元の MIPLIB で、直し (ENOMOTO_MIP_ORBHIDE) が効く (再スタートの前処理がオービトープの列を消す) 問題を数える。
PKG=<置き場> [J=並列数] python3 orbhide_hit.py スレッド 秒 出力.jsonl"""
import json,os,subprocess,sys,re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
R=Path(__file__).resolve().parents[2];nt,tl,out=sys.argv[1],sys.argv[2],Path(sys.argv[3])
done={json.loads(l)['problem'] for l in open(out)} if out.exists() else set()
e={k:v for k,v in os.environ.items() if not k.startswith('ENOMOTO_')};e.update(OPENBLAS_NUM_THREADS='1',PYTHONPATH=os.environ['PKG'],ENOMOTO_MIP_LOG='1',ENOMOTO_MIP_THREADS=nt,ENOMOTO_T_MIP_SEED='1')
def one(f):
    if f.stem in done: return
    p=subprocess.run([sys.executable,str(R/'scripts/run_miplib_benchmark.py'),'--worker-ours',str(f),'--time-limit',tl,'--threads',nt],env=e,capture_output=True,text=True,cwd='/')
    r=next((json.loads(l) for l in reversed(p.stdout.splitlines()) if l.startswith('{')),{'status':'crash'});h=re.findall(r'ORBHIDE: (\d+) columns',p.stderr)
    row=dict(problem=f.stem,nt=int(nt),status=r['status'],obj=r.get('objective'),time=r.get('time'),restarts=len(re.findall(r'MIP: restart \d+ \(',p.stderr)),orbitopes=(re.findall(r'MIP: orbitopes (\d+):',p.stderr) or [0])[-1],hide=[int(x) for x in h])
    with open(out,'a') as g: g.write(json.dumps(row)+'\n')
with ThreadPoolExecutor(int(os.environ.get('J','1'))) as x: list(x.map(one,sorted((R/'.miplib_cache').glob('*.mps'))))
print('効いた',[ (r['problem'],r['hide']) for r in map(json.loads,open(out)) if r['hide']])
