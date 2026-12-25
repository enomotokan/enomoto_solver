# ログの中で時刻 (…s) が大きく飛ぶ所を出す
import sys,gzip,re
for f in sys.argv[1:]:
    p=0;pl='';print('==',f.split('/')[-1]);g=[]
    for l in gzip.open(f,'rt',errors='replace'):
        m=re.search(r'\((\d+\.\d+)s\)|\bat (\d+\.\d+)s|\bt=(\d+\.\d+)|^\s*(\d+\.\d+)s',l)
        if not m: continue
        t=float(next(x for x in m.groups() if x))
        if t>p and t<=301:
            g.append((t-p,p,t,pl[:170],l.strip()[:170])); p=t; pl=l.strip()
    for x in sorted(g,reverse=True)[:4]: print('%.1f (%.1f→%.1f)\n   前 %s\n   後 %s'%x)
