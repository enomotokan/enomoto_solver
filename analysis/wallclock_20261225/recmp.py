"""run_clock.py の出力を、秒と診断の行を除いて比べ直す: python3 recmp.py <置き場> 1,0.001,3"""
import sys
from pathlib import Path
a=sys.argv[1:]; sys.argv=['x']; sys.path.insert(0,str(Path(__file__).parent))
from recmp_lib import lines,first
O=Path(a[0]); S=a[1].split(',')
for s in S[1:]:
    for p in sorted({f.name.split(f'_{S[0]}.log')[0] for f in O.glob(f'*_{S[0]}.log.gz')}):
        g=O/f'{p}_{s}.log.gz'
        if not g.exists(): continue
        x,y=lines(O/f'{p}_{S[0]}.log.gz'),lines(g); i=first(x,y)
        if i is not None: print(f'## {p} {s} {i} [{len(x)},{len(y)}]\n   {x[i][:260]}\n   {y[i][:260]}')
