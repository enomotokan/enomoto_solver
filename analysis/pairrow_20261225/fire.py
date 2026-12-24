"""前処理だけを回し、PAIRROW が前処理の中で足した同値・固定・衝突の組の数を書く (道筋が変わる問題を選ぶ)。
python3 fire.py <p58 か applied か all> <出力.json> [並列]。applied は count.jsonl で同値か新しい組のある問題"""
import json,os,re,subprocess,sys
from concurrent.futures import ThreadPoolExecutor
D=os.path.dirname(os.path.abspath(__file__)); R=os.path.dirname(os.path.dirname(D)); S=json.load(open(f'{D}/sets.json'))
app=[d['p'] for d in map(json.loads,open(f'{D}/count.jsonl')) if 'm' in d and (any(d[c]['edges'] or d[c]['equiv']!=d['base_equiv'] for c in('c1','c2')))]
A={'p58':S['p58'],'applied':app,'all':sorted({*sum(S.values(),[])})}[sys.argv[1]]
E={k:v for k,v in os.environ.items() if not k.startswith('ENOMOTO_')}
E.update(ENOMOTO_MIP_PAIRROW='1',ENOMOTO_MIP_DIAG_PAIRROW='1',ENOMOTO_MIP_LOG='1',ENOMOTO_MIP_THREADS='1',OPENBLAS_NUM_THREADS='1')
P=re.compile(r'equivalences (\d+), fixings (\d+), new conflict pairs (\d+)')
def run(p):
    r=subprocess.run([sys.executable,f'{R}/scripts/enomoto_mip_cli.py',f'{R}/.miplib_cache/{p}.mps','--threads','1','--time-limit','60'],env=E,capture_output=True,text=True)
    t=r.stdout+r.stderr; m=[tuple(map(int,x)) for x in P.findall(t)]
    return p,{'calls':len(m),'equiv':sum(x[0] for x in m),'fix':sum(x[1] for x in m),'edges_max':max((x[2] for x in m),default=0),'counted':'PAIRROW_COUNT' in t}
with ThreadPoolExecutor(int(sys.argv[3]) if len(sys.argv)>3 else 4) as ex: o=dict(ex.map(run,A))
json.dump(o,open(sys.argv[2],'w'),indent=0)
f={p:d for p,d in o.items() if d['equiv'] or d['fix'] or d['edges_max']}
print(len(A),'問のうち働いた',len(f)); [print(p,d) for p,d in f.items()]
