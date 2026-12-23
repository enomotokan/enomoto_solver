"""ROOTCAP の枠が残りより小さい回ごとに、使った秒・枠で見送った発見法・解を出した発見法・1 本の枠 (each) を超えた発見法を出す (候補 V、Fnaw)。
python3 rootcap_detail.py <ログ (gz) ...>"""
import gzip,glob,re,sys
RX=re.compile(r"MIP: ROOTCAP h: root heuristics budget ([0-9.]+)s, ([0-9.]+)s each .*remaining ([0-9.]+)s, ([0-9.]+)s\)")
strip=lambda l: l.split("] ",1)[1] if l.startswith("[") and "] " in l else l
n=0;nb=0;nf=0
for f in sys.argv[1:]:
    L=[strip(x) for x in gzip.open(f,"rt",errors="replace").read().splitlines()]
    for i,s in enumerate(L):
        m=RX.match(s)
        if not m: continue
        n+=1
        tot,each,rem,t0=map(float,m.groups())
        if tot>=rem: continue
        hs=[];end=None;skip=0
        for s2 in L[i+1:]:
            h=re.match(r"MIP: root heuristic (.+?): (\w+) \((.*)\)",s2)
            if h:
                if "ROOTCAP" in h.group(3): skip+=1
                else:
                    try: hs.append((h.group(1),h.group(2),float(h.group(3).rstrip("s"))))
                    except: pass
            a=re.match(r"MIP: after root heuristics: incumbent (.*) \(([0-9.]+)s\)",s2)
            if a: end=(a.group(1)[:22],float(a.group(2))); break
            if s2.startswith("MIP: ROOTCAP h"): break
        nb+=1
        found=[(h[0],h[2]) for h in hs if h[1]=="found"]; nf+=bool(found)
        over=[(h[0],h[2]) for h in hs if h[2]>each*1.05]
        print(f.split("/")[-1][:42], f"枠 {tot:.1f} 1本 {each:.1f} 残り {rem:.0f} 使用 {round(end[1]-t0,1) if end else '?'} 枠で見送り {skip} found {found} 1本の枠超え {over}")
print("ROOTCAP 行",n,"枠<残り",nb,"そのうち発見法が解を出した",nf)
