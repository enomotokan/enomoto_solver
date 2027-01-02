# callgrind の出力から、関数ごとの自身の命令を (ファイル, 行) で数える: lines.py <out> <関数の部分名> <節> [上位]
import re,sys,collections as C
f,pat,n,top=sys.argv[1],sys.argv[2],int(sys.argv[3]),int(sys.argv[4])
nm={};cur=None;fi=None;line=0;skip=False;R=C.Counter();ff=None
def dec(s,tab,nmz={}):
    m=re.match(r"\((\d+)\)(?: (.*))?",s)
    if not m: return s
    if m[2]: nmz[tab,m[1]]=m[2]
    return nmz.get((tab,m[1]),"?")
for l in open(f):
    l=l.rstrip("\n")
    if l.startswith("fn="): cur=dec(l[3:],"fn"); continue
    if l.startswith("fl="): fi=dec(l[3:],"fl"); continue
    if l.startswith(("fi=","fe=")): fi=dec(l[3:],"fl"); continue
    if l.startswith("cfn="): dec(l[4:],"fn"); continue
    if l.startswith(("cfi=","cfl=")): dec(l[4:],"fl"); continue
    if l.startswith("cob=") or l.startswith("ob="): continue
    if l.startswith("calls="): skip=True; continue
    m=re.match(r"([+\-*]?)(\d*) (\d+)$",l)
    if m:
        if m[1]=="+": line+=int(m[2])
        elif m[1]=="-": line-=int(m[2])
        elif m[1]=="": line=int(m[2])
        if skip: skip=False; continue
        if cur and pat in cur: R[fi.split("/")[-1],line]+=int(m[3])
tot=sum(R.values()); print("計",tot/n)
src={}
import os
for (a,b),v in R.most_common(top):
    t=""
    for p in ("src/mip/"+a,):
        if os.path.exists(p): src.setdefault(p,open(p).read().split("\n")); t=src[p][b-1].strip()[:110] if b<=len(src[p]) else ""
    print(f"{v/n:9.0f} {100*v/tot:5.1f}% {a}:{b} {t}")
