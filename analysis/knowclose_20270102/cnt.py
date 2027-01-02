"""KNOWCLOSE の診断つきのログの数え: python3 cnt.py 名前 → 問題ごとに、捨てた節・断られた解・閉じた印"""
import gzip,json,glob,sys
t=dict(n=0,drop=0,cl=0,cd=0,rej=0,late=0)
for f in sorted(glob.glob(f'logs/{sys.argv[1]}_*')):
    T=gzip.open(f,'rt').read().splitlines(); J=lambda k:[json.loads(l.split(': ',1)[1]) for l in T if l.startswith('KNOWCLOSE '+k)]
    c,s,cl=J('clauses:'),J('sol:'),J('closed:'); L=[json.loads(l[11:].replace('NaN','null').replace('inf','null')) for l in T if l.startswith('LCGTHREAD: {')]
    r=next((json.loads(l) for l in reversed(T) if l.startswith('{"status')),{})
    if not L: continue
    d=sum(x['n'] for x in c); ca=[x['closed_at'] for x in L if x['closed_at']]; cd=[x for x in cl if not x['kept']]; rej=[x for x in s if not x['accepted'] or x['inc_after']-x['z_lcg']>1e-6*abs(x['inc_after'])]
    t['n']+=1; t['drop']+=d>0; t['cl']+=bool(ca); t['cd']+=bool(cd); t['rej']+=bool(rej)
    late=max([x['t']-a for x,a in zip(cl,ca)] or [0]); t['late']+=late>5
    if d or cd or rej or late>5: print(f.split('/')[-1][len(sys.argv[1])+1:-7],r.get('status'),round(r.get('time',0),1),'捨てた節',d,'/',sum(x['tree_clauses'] for x in L),'閉',ca,'捨て閉',[x['lim']-x['u'] for x in cd][:2],'断・大差',[(x['accepted'],x['z_lcg'],x['inc_after'],round(x['lim_after']-x['z_lcg'],9)) for x in rej][:2],'受け取りの遅れ %.1f'%late)
print(t)
