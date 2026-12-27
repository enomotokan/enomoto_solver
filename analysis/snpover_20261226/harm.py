"""期限に間に合わないときの道 (ENOMOTO_T_MIP_CHK_DL=2: いつも間に合わないとみなす) で、良い木の解を捨てる害を数える。
python3 harm.py <スレッド> <上限秒> <並列> <問題の一覧のファイル> → res_harm.jsonl。
late: 確かめられなかった数、drop: 木の解を捨てた行、guard: 途中で確かめた一番良い解に戻した行 (BESTGUARD)"""
import json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
D=Path(__file__).resolve().parent; WT=Path('/home/user/es_e'); th,tl,par,fn=sys.argv[1:5]; OUT=D/'res_harm.jsonl'
done={(r['problem'],r['th'],r['tl']) for r in map(json.loads,open(OUT))} if OUT.exists() else set()
def one(p):
    if (p,th,tl) in done or not (D.parents[1]/'.miplib_cache'/f'{p}.mps').exists(): return
    e={k:v for k,v in os.environ.items() if not k.startswith('ENOMOTO_')}
    e.update(OPENBLAS_NUM_THREADS='1',PYTHONPATH=str(WT/'python'),ENOMOTO_MIP_THREADS=th,ENOMOTO_T_MIP_SEED='1',ENOMOTO_MIP_LOG='1',ENOMOTO_T_MIP_CHK_DL='2')
    try: r=subprocess.run([sys.executable,str(WT/'scripts/run_miplib_benchmark.py'),'--worker-ours',str(D.parents[1]/'.miplib_cache'/f'{p}.mps'),'--time-limit',tl,'--threads',th],env=e,capture_output=True,text=True,cwd='/',timeout=float(tl)*4+120)
    except subprocess.TimeoutExpired: js={'problem':p,'th':th,'tl':tl,'status':'killed'}
    else:
        L=r.stderr.splitlines(); j=[l for l in r.stdout.splitlines() if l.startswith('{')]; res=json.loads(j[-1]) if j else {}
        g=lambda s:[l[:260] for l in L if s in l]; m=[re.search(r'(\d+) violated.* (\d+) rejected, (\d+) not checked',l) for l in g('ORIGCHK: checked')]
        js={'problem':p,'th':th,'tl':tl,'status':res.get('status'),'time':res.get('time'),'objective':res.get('objective'),'tpre':bool(g('TPRE: keeping')),'violated':int(m[-1][1]) if m and m[-1] else None,'rejected':int(m[-1][2]) if m and m[-1] else None,'late':int(m[-1][3]) if m and m[-1] else None,'drop':g('TPRE_RECHK'),'guard':g('BESTGUARD')}
    open(OUT,'a').write(json.dumps(js,ensure_ascii=False)+'\n')
with ThreadPoolExecutor(int(par)) as ex: list(ex.map(one,open(fn).read().replace(',',' ').split()))
R=[json.loads(l) for l in open(OUT)]; R=[r for r in R if (r['th'],r['tl'])==(th,tl)]
print(f"{th}T {tl} 秒: 問題 {len(R)}、前処理の解を控えた {sum(bool(r.get('tpre')) for r in R)}、確かめが要った {sum((r.get('late') or 0)>0 for r in R)}、受け取りで退けた {sum((r.get('rejected') or 0)>0 for r in R)}、終わりで捨てた {sum(bool(r.get('drop')) for r in R)}、控えに戻した {sum(bool(r.get('guard')) for r in R)}")
for r in R:
    if r.get('drop') or r.get('guard') or r.get('rejected'): print(r)
