# callgrind の生の出力から、指定した関数の呼び元ごとの命令数 (節の上限 2 つの差)
import re,sys
def ld(f,pat):
    names={};cur=None;d={};cf=None;nx=False
    def nm(s):
        m=re.match(r"\((\d+)\)(?: (.*))?$",s)
        if m[2]: names[m[1]]=m[2]
        return names.get(m[1],m[1])
    for l in open(f):
        l=l.rstrip("\n")
        if l.startswith("fn="): cur=nm(l[3:])
        elif l.startswith("cfn="): cf=nm(l[4:])
        elif l.startswith("calls="): nc=int(l[6:].split()[0]); nx=True
        elif nx:
            nx=False
            if pat in cf:
                e=d.setdefault(cur,[0,0]); e[0]+=int(l.split()[1]); e[1]+=nc
    return d
a,b=ld(sys.argv[1],sys.argv[4]),ld(sys.argv[2],sys.argv[4]); n=int(sys.argv[3])
r={k:(b[k][0]-a.get(k,[0,0])[0],b[k][1]-a.get(k,[0,0])[1]) for k in b}; t=sum(v[0] for v in r.values())
print("計/節",t//n)
for k,v in sorted(r.items(),key=lambda e:-e[1][0])[:9]: print(f"{100*v[0]/t:5.1f}% {v[0]/n:9.0f} 呼 {v[1]/n:8.1f} {k[:120]}")
