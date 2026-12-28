"""P58 の時間切れの組で、既定と `l` のログの最初の食い違いを出す (秒の行は除く)。python3 pfx_l.py (logs/ が要る)"""
import gzip,json,re
R={}
for d in map(json.loads,open('res_p58l.jsonl')): R.setdefault(d['problem'],{})[d['tag']]=d['result']
def L(t,p):
    o=[]
    for l in gzip.open(f'logs/{t}_{p}_s1.log.gz','rt'):
        if "TRSTAT" in l: continue
        l=re.sub(r"secs \S+","secs T",l); l=re.sub(r"\d\.\d+e-\d+","E",l); l=re.sub(r"\(\d+\.\d+%?.*?\)","()",l)
        l=re.sub(r'\d+(\.\d+)?(e-?\d+)?\s?(ms|s)\b','T',l.strip()); o.append(l)
    return o
for p,v in sorted(R.items()):
    a,b=v['p58_def'],v['p58_l']
    if a['nodes']==b['nodes'] and a['bound']==b['bound'] and a['objective']==b['objective']: continue
    x,y=L('p58_def',p),L('p58_l',p)
    i=next((i for i,(s,t) in enumerate(zip(x,y)) if s!=t),min(len(x),len(y)))
    print(p,len(x),len(y),i,'|',(x[i:i+1] or ['-'])[0][:110],'|',(y[i:i+1] or ['-'])[0][:110])
