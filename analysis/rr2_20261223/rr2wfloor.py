"""WS の w の下限 (RR2FIX w: elapsed so far) で最初の根の再スタートが通った所の、相対ギャップ・G/Δ・元の見積もり・下限と、def との時間の比を並べる: python3 rr2wfloor.py (analysis/rr2_20261223 で)"""
import gzip,re,glob,json
TW=re.compile(r"^MIP: ROOTRESTART2 tree work: ([0-9.]+)s \(RR2FIX w: elapsed so far; root LP ([-0-9.eE+]+), root bound ([-0-9.eE+]+), incumbent ([-0-9.eE+inf]+), cut loop ([0-9.]+)s")
DEC=re.compile(r"^MIP: ROOTRESTART2 (end|heur resume check|cut round[^:]*): .*-> restart (true|false)")
T={}
for f in glob.glob('res_fx_*.jsonl')+glob.glob('res_p58_*_dWS*.jsonl'):
    for l in open(f):
        r=json.loads(l); a=r['tag'].split('_')
        if len(a)<3: continue
        T[(a[0],a[1],a[2],r['problem'],r['seed'])]=r['result']['time'] if r['result']['status']=='optimal' else r['tl']
for f in sorted(glob.glob('logs/*_WS_t*_ours.log.gz')):
    n=f.split('/')[-1]; m=re.match(r"(fx|p58)_WS_(t[14])_(.*)_s(\d)_ours",n)
    if not m: continue
    pre,th,p,s=m.groups(); s=int(s)
    last=None; hit=None
    for x in gzip.open(f,'rt',errors='replace'):
        if x.startswith('MIP: restart '): break
        mm=TW.match(x)
        if mm: last=mm
        d=DEC.match(x)
        if d and d[2]=='true' and last is not None: hit=last; break
    if not hit: continue
    el,lp,lb,ub,t=map(float,hit.groups())
    r=(ub-lb)/(lb-lp) if lb>lp else float('inf')
    base='def' if pre=='p58' else ('def66' if (s==1 or th=='t4') else 'def')
    tb=T.get((pre,base,th,p,s)); tw=T.get((pre,'WS',th,p,s))
    q=(tw+10)/(tb+10) if tb is not None and tw is not None else float('nan')
    print(f"{n[:-12]:40s} 相対ギャップ {(ub-lb)/max(abs(ub),1e-9):.4f} G/D {r:8.3f}  元 {t*r:8.2f}s  下限 {el:6.2f}s  比 {q:.2f}")
