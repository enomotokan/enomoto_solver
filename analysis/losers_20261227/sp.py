# 段ごとの秒: hloss_20261226/split.py の読み手で、logs/ の def・d23・highs を並べる
import sys,json,gzip;sys.argv=sys.argv[:1];sys.path.insert(0,'../hloss_20261226')
import split
for l in open('res.jsonl'):
    r=json.loads(l);T=gzip.open(f"logs/{r['tag']}_{r['problem']}_t1_s{r['seed']}.log.gz",'rt',errors='replace').read()
    d=split.ours(T,r['result']['time']) if r['who']=='ours' else split.highs(T)
    print(r['problem'],r['tag'],r['seed'],{k:(round(v,1) if isinstance(v,float) else v) for k,v in d.items()} if isinstance(d,dict) else d)
