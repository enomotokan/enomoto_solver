"""run.jsonl と logs/ から、元と書き換えの秒・終わり・根の LP・根のカットの後の下界を並べる: python3 knap_tab.py [形の名 …]"""
import json,gzip,re,sys
from pathlib import Path
D=Path(__file__).resolve().parents[1]; F=sys.argv[1:] or ['orig','knap']
L=[json.loads(l) for l in open(D/'run.jsonl')]; L=[r for r in L if 'th' in r and r['tag'].split(':')[1] in F]
for r in sorted(L,key=lambda r:(-r['th'],r['tag'].split(':')[0],r['seed'],F.index(r['tag'].split(':')[1]))):
    z=r['result']; f=D/'logs'/(r['tag'].replace(':','_')+f"_s{r['seed']}_t{r['th']}.log.gz"); T=gzip.open(f,'rt').read() if f.exists() else ''
    a=re.findall(r'MIP: root LP (-?[\d.e+-]+) \(',T); i=T.find('node '); b=re.findall(r'cut round \d+:.*?obj (-?[\d.e+-]+) \((\d+\.\d+)s\)',T)
    print(f"{r['th']}T s{r['seed']} {r['tag']:24s} {z['status']:10s} {z['time']:7.1f}秒 解 {z['objective']} 下界 {z['bound']} 節 {z['nodes']} 根LP {a[0] if a else None} カット後 {b[-1] if b else None}")
