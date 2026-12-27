import gzip,re,sys,json,collections
for f in sys.argv[1:]:
    L=gzip.open(f,'rt').read().splitlines()
    res=None
    for l in L:
        if l.startswith('{"status"'): res=json.loads(l)
    opt=res['objective'] if res else None
    incs=[]; rst=0; sub=collections.Counter(); subt=0.0; subsrc=collections.Counter()
    for l in L:
        m=re.search(r'restart (\d+)',l)
        if m: rst=max(rst,int(m.group(1)))
        m=re.match(r'MIP: new incumbent (\S+) at node (\d+) \(([\d.]+)s\) \[(.*)\]',l)
        if m: incs.append((float(m.group(1)),int(m.group(2)),float(m.group(3)),m.group(4),rst))
        m=re.match(r'MIP:\s+sub-MIP: .*status (\w+), nodes (\d+).*?, ([\d.]+)s, ',l)
        if m: sub[m.group(1)]+=1; subt+=float(m.group(3))
    hit=[i for i in incs if opt is not None and abs(i[0]-opt)<=1e-6*max(1,abs(opt))]
    h=hit[0] if hit else None
    srcs=collections.Counter(i[3] for i in incs)
    print(f.split('_ours')[0], 'T=%.1f'%res['time'], 'N=%d'%res['nodes'], 'opt@', (h[1],h[2],h[3],'rst%d'%h[4]) if h else None, 'ninc',len(incs),'sub',dict(sub),'subt %.1f'%subt)
