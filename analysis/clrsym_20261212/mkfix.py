import sys,collections,re
src,dst=sys.argv[1],sys.argv[2]
lines=open(src).read().split('\n')
# find a vertex row for color 0: L row with 3 x*_0 columns and c0
rows=collections.defaultdict(list);sec=None
for l in lines:
    if l and l[0]!=' ': sec=l.split()[0];continue
    t=l.split()
    if sec=='COLUMNS' and t and 'MARKER' not in l:
        for i in range(1,len(t),2): rows[t[i]].append(t[0])
for r,cs in rows.items():
    xs=[c for c in cs if c.startswith('x')]
    if len(xs)==3 and all(c.endswith('_0') for c in xs) and 'c0' in cs: break
es=[c[:-2] for c in xs]; print('vertex row',r,es)
out=[]
for l in lines:
    out.append(l)
    if l.startswith('BOUNDS'):
        for k,e in enumerate(es): out.append(f' LO bnd           {e}_{k}  1')
open(dst,'w').write('\n'.join(out))
