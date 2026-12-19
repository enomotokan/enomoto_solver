# wachrst_20261209 の回を並べる: 状態・秒・ノード・木の中の再スタートの数・判定 (q, 新たな固定 / 根で自由, ガード)
import json,sys,gzip,re,glob,os
os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)),'logs'))
for f in sorted(glob.glob('*.json')):
    b=f[:-5]
    js=[l for l in open(f) if l.startswith('{')]
    r=json.loads(js[-1]) if js else {}
    log=gzip.open(b+'.err.gz','rt').read() if os.path.exists(b+'.err.gz') else ''
    tr=len(re.findall(r'MIP: TREE restart:',log))
    g=re.findall(r'TRSTAT: due .*? q ([0-9.]+) .*?newly (\d+)/(\d+).*guard (\S+)',log)
    print(f"{b:28s} {r.get('status','?')[:4]} {r.get('time',0):6.1f} nodes {r.get('nodes')} 木の再スタート {tr} 判定 {[(q,n,gd) for q,n,fr,gd in g][:4]}")
