# 最初の根 (再スタート・副問題の前) だけを読む: 前の段の下界と向き、普通のカットの周・本数・下界、分数の列、最初の木の下界の進み
import re,sys,os
fl=lambda x:"%.7g"%float(x)
for f in sys.argv[1:]:
    root=None;pre=None;cos=[];cr=[];fr="-";nd=[];end=None;stop=False
    for l in open(f,errors="replace"):
        if not root and (m:=re.search(r"MIP: root LP (-?[\d.e+-]+) \(",l)): root=m[1]
        if m:=re.search(r"root loop end \S+ -> (\S+),|point: \S+ -> (\S+?),",l): pre=pre if stop else (m[1] or m[2])
        if not stop and (m:=re.search(r"objective mean ([\d.]+) max ([\d.]+)",l)): cos.append(m[1])
        if not stop and (m:=re.search(r"^MIP: cut round (\d+): (\d+) cuts \(of.*obj (-?[\d.e+-]+) \(([\d.]+)s\)",l)):
            if cr and int(m[1])<=cr[-1][0]: stop=True
            else: cr.append((int(m[1]),int(m[2]),m[3],m[4]))
        if fr=="-" and (m:=re.search(r"(\d+) fractional binaries",l)): fr=m[1]
        if cr and re.search(r"root heuristic|sub-MIP|after root heur|^MIP: restart 1",l): stop=True
        if re.search(r"^MIP: restart 1",l): end=1
        if not end and (m:=re.search(r"^MIP:\s+([\d.]+)s nodes\s+(\d+) open\s+\d+ lb (\S+) ub",l)) and m[3]!="inf": nd.append((int(m[2]),fl(m[3]),float(m[1])))
    o=open(f.replace("log__","out_")).read(); w=re.search(r'"bound": ([^,]+), "nodes": (\d+), "time": ([\d.]+)',o)
    n=[x for x in nd if x[0]<=300]
    print("%-28s"%os.path.basename(f)[5:-4],"前",fl(pre) if pre else "-","cos",cos[:3],"| 普通",len(cr),"周",sum(c[1] for c in cr),"本",(fl(cr[0][2])+"→"+fl(cr[-1][2])+" @"+cr[-1][3]) if cr else "","| 分数",fr,"| 木",n[:1]+n[1:][-1:],"末",nd[-1:],"| 終",w and (w[1][:9],w[2],w[3][:5]))
