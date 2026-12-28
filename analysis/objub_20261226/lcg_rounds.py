"""専用スレッドの LCG の区切り (rounds)・学んだ節・木に渡した節とメモリ: python3 lcg_rounds.py 結果.jsonl... (ログは ../removeC_20261224/logs)"""
import gzip,json,re,sys
print('| 問題 | 種 | 腕 | rounds | learned | tree_clauses | lcg_secs | MB |\n|---|---|---|---|---|---|---|---|')
for f in sys.argv[1:]:
    for l in open(f):
        r=json.loads(l)
        if r['threads']<4: continue
        g=lambda k,m: (re.findall(rf'"{k}": ([-\d.e]+)',m) or ['-'])[0]
        ms=[x for x in gzip.open(f"../removeC_20261224/logs/{r['tag']}_{r['problem']}_s{r['seed']}.log.gz",'rt') if x.startswith('LCGTHREAD: {')]
        for m in ms or ['']:
            print('|',' | '.join([r['problem'],str(r['seed']),r['tag'],*[g(k,m) for k in('rounds','learned','tree_clauses','lcg_secs')],str((r['rss_kb'] or 0)//1024)]),'|')
