# 節の上限 2 つの命令数の差 → 木だけの関数の順位
import re,sys
def ld(f):
    d={}
    for l in open(f):
        m=re.match(r"\s*([\d,]+) \(\s*[\d.]+%\)\s+(.*)",l)
        if m and 'PROGRAM' not in m[2]:
            k=re.sub(r" \[.*","",m[2]); k=re.sub(r"^.*?:(?=[<_a-zA-Z])","",k,1); d[k]=d.get(k,0)+int(m[1].replace(",",""))
    return d
a,b=ld(sys.argv[1]),ld(sys.argv[2]); n=int(sys.argv[3]); t=sum(b.values())-sum(a.values())
print(f"計 {t/n:.0f} 命令/節")
for k,v in sorted(((k,b[k]-a.get(k,0)) for k in b),key=lambda e:-e[1])[:int(sys.argv[4])]: print(f"{100*v/t:5.1f}% {v/n:9.0f} {k[:150]}")
