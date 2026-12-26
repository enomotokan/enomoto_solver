"""消す前後の道筋の一致: 同じ (問題, 種, スレッド, 環境変数) を 2 つの置き場で解き、状態・値・ノード数・反復数を比べる。
python3 path_rm.py 出力.jsonl 前の置き場 後の置き場 スレッド 秒 並列 札[=SUMCUT の値] 問題...   どちらかが時間切れの組は「比べられない」"""
import json,os,re,subprocess,sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
R=Path(__file__).resolve().parents[2]
out,a,b,nt,tl,J,tag=sys.argv[1:8];P=sys.argv[8:]
e0={k:v for k,v in os.environ.items() if not k.startswith('ENOMOTO_')};e0.update(OPENBLAS_NUM_THREADS='1',ENOMOTO_MIP_LOG='1',ENOMOTO_T_MIP_SEED='1',ENOMOTO_MIP_THREADS=nt)
if '=' in tag: e0['ENOMOTO_MIP_SUMCUT']=tag.split('=')[1]
def one(p,pk):
    q=subprocess.run([sys.executable,str(R/'scripts/run_miplib_benchmark.py'),'--worker-ours',str(R/f'.miplib_cache/{p}.mps'),'--time-limit',tl,'--threads',nt],env={**e0,'PYTHONPATH':pk},capture_output=True,text=True,cwd='/')
    r=next((json.loads(l) for l in reversed(q.stdout.splitlines()) if l.startswith('{')),{'status':'crash'})
    it=re.findall(r'lp_iters +(\d+)',q.stderr);s=[re.sub(r'\(?[\d.]+s\)?','',l) for l in q.stderr.splitlines() if 'SUMCUT' in l]
    return [r.get('status'),r.get('objective'),r.get('nodes'),it[-1] if it else None,s],r.get('time')
def pair(p):
    (x,tx),(y,ty)=one(p,a),one(p,b);tlim='time_limit' in(x[0],y[0]);r='一致' if x==y else '比べられない' if tlim else '違う'
    open(out,'a').write(json.dumps(dict(tag=tag,problem=p,nt=nt,res=r,before=x,after=y,time=[tx,ty]),ensure_ascii=False)+'\n');print(tag,p,nt,r,x[:4],y[:4],tx,ty,flush=True)
with ThreadPoolExecutor(int(J)) as ex: list(ex.map(pair,P))
