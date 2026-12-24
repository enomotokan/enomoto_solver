"""cachegrind の出力 2 つの、関数ごとの命令数の差 (全体に対する %)。python3 cgd.py <札1> <札2> <問題>... (S の下の cg_<問題>_<札> を読む)"""
import re,collections,sys
S="/tmp/claude-0/s/987882697773/scratchpad/"
def rd(f):
    d=collections.Counter(); fn=None
    for l in open(f,errors="replace"):
        if l.startswith("fn="): fn=re.sub(r"17h[0-9a-f]{16}E?|::h[0-9a-f]{16}","",l[3:].strip())
        elif l[:1].isdigit(): d[fn]+=int(l.split()[1])
    return d
for p in sys.argv[3:]:
    a,b=rd(S+f"cg_{p}_{sys.argv[1]}"),rd(S+f"cg_{p}_{sys.argv[2]}"); T=sum(a.values()); print("==",p,f"{T/1e9:.2f}G",f"{100*(sum(b.values())/T-1):+.2f}%")
    for k in sorted(set(a)|set(b),key=lambda k:-abs(b[k]-a[k]))[:7]: print(f"  {100*(b[k]-a[k])/T:+7.2f}%  {100*a[k]/T:5.2f} -> {100*b[k]/T:5.2f}",k[:110])
