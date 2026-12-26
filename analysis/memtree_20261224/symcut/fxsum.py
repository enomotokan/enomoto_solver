"""SYMFIXW の突き合わせの集計: python3 fxsum.py 名前.."""
import json,collections,re,glob,sys
S='/tmp/claude-0/s/646460386404/scratchpad/'
for n in sys.argv[1:]:
    R=[json.loads(l) for l in open(S+f'sc_{n}.jsonl')]; c=collections.Counter(); hit=set()
    for f in glob.glob(S+f'sck/{n}/*'):
        t=open(f,errors='replace').read(); c['panic']+='panicked' in t
        for a,b,g,x in re.findall(r'SYMFIXW: restart \d+: (\d+) bounds copied along the orbits \((\d+) integer columns fixed, (\d+) generators, (\d+) crossed',t):
            c['再スタート']+=1; c['生成元あり']+=int(g)>0; c['写した境界']+=int(a); c['固定']+=int(b); c['越え']+=int(x)
            if int(a): c['広げた回']+=1; hit.add(re.sub(r'_\d+_\d+\.log$','',f.split('/')[-1]))
        for co in re.findall(r'SYMCUT: restart .*?, columns (\d+)',t): c['落 columns']+=int(co)
    print(n,len(R),dict(collections.Counter(r['status'] for r in R)),'真値あり',sum(bool(r['known']) for r in R),'誤り',[(r['name'],r['bad'],r.get('objective'),r['true']) for r in R if r['bad']][:20]); print('  ',dict(c),'広げた問題',len(hit),'うち真値あり',sum(bool(r['known']) for r in R if r['name'] in hit))
