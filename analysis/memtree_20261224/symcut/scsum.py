import json,collections,re,glob,sys
S='/tmp/claude-0/s/646460386404/scratchpad/'
for n in sys.argv[1:]:
    R=[json.loads(l) for l in open(S+f'sc_{n}.jsonl')]; t0=collections.Counter(); hit=set()
    for f in glob.glob(S+f'sck/{n}/*'):
        t=open(f,errors='replace').read(); t0['panic']+='panicked' in t
        for a,b,c,why in re.findall(r'SYMCUT: restart \d+: (\d+) generators hold in the rows, (\d+) with the carried cuts set aside \(of (\d+); ([^)]*)',t):
            t0['確かめ']+=1; t0['元']+=int(c); t0['行だけ']+=int(a); t0['除いて']+=int(b)
            for w,x in re.findall(r'(parent|eliminated columns|, columns|, rows) (\d+)',why): t0['落 '+w.strip(', ')]+=int(x)
            if int(b)>int(a): t0['効いた回']+=1; hit.add(re.sub(r'_\d+_\d+\.log$','',f.split('/')[-1]))
    K={r['name']:r for r in R}; H=[K[h] for h in hit if h in K]; N=sorted(r.get('nodes') or 0 for r in H)
    print(n,len(R),dict(collections.Counter(r['status'] for r in R)),'真値あり',sum(bool(r['known']) for r in R),'誤り',[(r['name'],r['bad'],r.get('objective'),r['true']) for r in R if r['bad']][:20]); print('  ',dict(t0),'効いた問題',len(H),'うち真値あり',sum(bool(r['known']) for r in H),'ノード 中央/最大',(N[len(N)//2],N[-1]) if N else None)
