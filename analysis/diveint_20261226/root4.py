"""軽い題の 4T: 根の sub-MIP (木の進みの最初の行の前)・木へ入る時刻・最適値に届いた時刻を並べる (HEAD5 の依頼、12-27)。python3 root4.py ログ..."""
import gzip,re,sys,json,collections
for f in sys.argv[1:]:
    L=gzip.open(f,'rt',errors='replace').read().splitlines()
    res=next((json.loads(l) for l in L if l.startswith('{"status"')),None)
    opt=res['objective'] if res else None
    tree_t=None; root=[]; allsub=collections.Counter(); subt=0.0; inc=None
    for l in L:
        m=re.match(r'MIP:\s+([\d.]+)s nodes\s+(\d+)',l)
        if m and tree_t is None: tree_t=float(m.group(1))
        m=re.match(r'MIP:\s+(?:parallel )?sub-MIP(?: \(([^)]*)\))?: .*?status (\w+), nodes (\d+).*?, ([\d.]+)s',l)
        if m:
            allsub[m.group(2)]+=1; subt+=float(m.group(4))
            if tree_t is None: root.append(f"{(m.group(1) or '')[:8]}:{m.group(2)[:4]}/{m.group(3)}/{float(m.group(4)):.2f}")
        m=re.match(r'MIP: new incumbent (\S+) at node (\d+) \(([\d.]+)s\) \[(.*)\]',l)
        if m and inc is None and opt is not None and abs(float(m.group(1))-opt)<=1e-6*max(1,abs(opt)): inc=(int(m.group(2)),float(m.group(3)),m.group(4)[:20])
    name=f.split('/')[-1].replace('_ours.log.gz','')
    print(f"{name} T={res['time']:.1f} N={res['nodes']} 木へ {tree_t} 最適 {inc} sub {dict(allsub)} {subt:.1f}s | 根 {len(root)}: {' '.join(root[:12])}")
