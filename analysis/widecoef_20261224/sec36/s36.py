"""m36.sh の出力のまとめ: s36.py 出力"""
import sys
from collections import defaultdict
d=defaultdict(lambda:defaultdict(list))
for l in open(sys.argv[1]):
    v=l.split(); z="%s %.8g"%(v[5],float(v[6])) if len(v)>6 and v[6]!="None" else " ".join(v[5:]) or "なし"; d[tuple(v[:4])][z].append(int(v[4]))
for k,c in d.items(): print(*k,"|"," ; ".join(f"{z} ×{len(s)}"+(f" 種 {sorted(s)}" if len(s)<=8 else "") for z,s in sorted(c.items(),key=lambda x:-len(x[1]))))
