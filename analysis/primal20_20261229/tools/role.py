"""E0 のログから: 役の出入り・大近傍探索の回数と改善・退いた時の暫定解と、その後の改善・暫定解の出どころ。role.py 名前の頭..."""
import re,sys,json,os,glob
from collections import Counter
R="/home/user/p20"
S={l.split()[0]:float(l.split()[1]) for l in open(R+"/opt.txt")}
pre=sys.argv[1] if len(sys.argv)>1 else "e0_"
print("| 問題 | 終わりの解 / 下界 / 節 | 最適 | 根の LP | 木の始まり | 最後の改善 | 改善の出どころ | 役の出入り (秒・回・改善) | 木の回数 | 停滞で退いた |\n|"+"---|"*10)
for f in sorted(glob.glob(f"{R}/logs/{pre}*.log")):
    n=os.path.basename(f)[:-4]; p=n[len(pre):]; q=next((k for k in S if p.startswith(k)),p); j=json.load(open(f[:-4]+".json")) if os.path.exists(f[:-4]+".json") else {}
    inc=[];rolez=[];lp=tr=None;cl=Counter();im=Counter()
    for l in open(f,errors="replace"):
        if l.startswith("MIP: new incumbent"):
            m=re.match(r"MIP: new incumbent (\S+) at node (\d+) \((\S+)s\) \[(.*)\]",l)
            if m: inc.append((float(m[1]),float(m[3]),m[4]))
        elif l.startswith("MIP: root LP ") and " iters, " in l and lp is None: lp=re.search(r"([\d.]+)s\)",l)[1]
        elif "tree search" in l and tr is None and (m:=re.search(r"\(?([\d.]+)s\)?",l)): tr=m[1]
        elif l.startswith("HEURROLE") and "in role" in l:
            m=re.search(r"entry (\d+) ([\d.]+)s in role \((.*?)\), (\d+) LNS calls, (\d+) improved",l); rolez.append(f"{m[2]}s/{m[4]}/{m[5]}{'退' if 'back' in m[3] else ''}")
        elif "ALNS-CP tid" in l and "relaxed" in l:
            t=re.search(r"tid (\d+) (\S+)",l); st=re.search(r"relaxed \S+ (\S+) improved (\S+)",l); cl[(t[1],st[1])]+=1; im[t[1]]+=st[2]=="true"
    src=Counter(re.sub(r"other thread: ?|\(.*\)","",s).strip() for _,_,s in inc)
    print("|",p,"|",j.get("objective"),"/",j.get("best_bound"),"/",j.get("nodes"),"|",S.get(q),"|",lp,"|",tr,"|","%.0f秒"%inc[-1][1] if inc else "-","|"," ".join(f"{a}×{b}" for a,b in src.most_common(6)),"|"," ".join(rolez) or "なし","|"," ".join(f"t{a}{b[:5]}{c}" for (a,b),c in sorted(cl.items())),"改善",dict(im),"|","|")
