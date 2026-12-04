# res_mgscan.jsonl から見張りの断り行を問題ごとに並べる
import json,sys
rows={}
for l in open(sys.argv[1] if len(sys.argv)>1 else 'res_mgscan.jsonl'):
    r=json.loads(l); R=r['result']
    mg=[x.split('copies not made:',1)[1].strip() for x in R.get('keep',[]) if 'copies not made' in x]
    other=[x for x in R.get('keep',[]) if 'memory guard' in x and 'copies not made' not in x]
    rows.setdefault(r['problem'],{})[r['cfg'].replace('dist-','').replace('_t4','')]=(R['status'],R['time'],R['objective'],r['max_rss_mb'],mg,other)
for p,d in rows.items():
    print(p)
    for c,(s,t,o,rss,mg,ot) in d.items():
        print(f"  {c:9s} {s:11s} {t:6.1f}s obj={o} rss={rss/1024:.1f}GB  断り: {'; '.join(mg) or 'なし'}")
        for x in ot: print('      ',x)
