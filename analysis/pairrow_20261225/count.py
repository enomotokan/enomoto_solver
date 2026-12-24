"""前処理の後の問題で、連続列の部分が同じ行の対を数える (`ENOMOTO_MIP_DIAG_PAIRROW`、src/mip/pairrow.rs の `diag`)。求解はしない。
python3 count.py <sets.json> <出力.jsonl> [1 問の上限秒 (既定 120)] [並列 (既定 4)]。終わった問題は飛ばす。小さいファイルから回す。
問題は .miplib_cache にあるもの。1 問 1 スレッド。上限を越えた問題・落ちた問題は `err` に書く。"""
import json,os,subprocess,sys,time
from concurrent.futures import ThreadPoolExecutor
R=os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sets=json.load(open(sys.argv[1])); out=sys.argv[2]; tl=float(sys.argv[3]) if len(sys.argv)>3 else 120; par=int(sys.argv[4]) if len(sys.argv)>4 else 4
done={json.loads(l)['p'] for l in open(out)} if os.path.exists(out) else set()
f=lambda n:f'{R}/.miplib_cache/{n}.mps'
A=sorted((n for n in {*sum(sets.values(),[])} if n not in done and os.path.exists(f(n))),key=lambda n:(os.path.getsize(f(n)),n))
E={k:v for k,v in os.environ.items() if not k.startswith('ENOMOTO_') or k.startswith('ENOMOTO_X')}
E.update(ENOMOTO_MIP_DIAG_PAIRROW='1',ENOMOTO_MIP_THREADS='1',OPENBLAS_NUM_THREADS='1')
def run(n):
    t=time.time(); d={'p':n}
    try:
        r=subprocess.run([sys.executable,f'{R}/scripts/enomoto_mip_cli.py',f(n),'--threads','1','--time-limit',str(tl)],env=E,capture_output=True,text=True,timeout=2*tl+60)
        l=[x for x in r.stdout.splitlines() if x.startswith('PAIRROW_COUNT ')]
        if l: d.update(json.loads(l[0][14:]))
        else: d['err']=f'rc {r.returncode}: '+(r.stdout+r.stderr)[-150:]
    except subprocess.TimeoutExpired: d['err']='時間切れ'
    d['wall']=round(time.time()-t,1); return d
with ThreadPoolExecutor(par) as ex, open(out,'a') as o:
    for d in ex.map(run,A): o.write(json.dumps(d,ensure_ascii=False)+'\n'); o.flush()
