import sys,re
rows=[]
for l in open(sys.argv[1]):
    m=re.match(r'^ ?([A-Z ])\s+(\d+)\s+(\d+)\s+(\d+)\s+([\d.]+)%\s+(\S+)\s+(\S+)\s+(\S+)\s+.*\s([\d.]+)s\s*$',l)
    if m: rows.append((float(m.group(9)),int(m.group(2)),m.group(6),m.group(7)))
step=float(sys.argv[2]) if len(sys.argv)>2 else 30
nxt=0
for t,n,b,s in rows:
    if t>=nxt: print(f"{t:7.1f} nodes {n:6d} lb {b} ub {s}"); nxt=t+step
t,n,b,s=rows[-1]; print(f"{t:7.1f} nodes {n:6d} lb {b} ub {s} (last)")
