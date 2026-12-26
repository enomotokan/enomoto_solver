"""過去のログ (analysis/ の 2026-12-15 以降の *.log など) の木の中の再スタートごとに、直前の全体の下界 → 持ち込んだカットつきの根の LP → やり直した根のカットのループの後、を拾う。
python3 jump.py > jump.txt。値は (値 − 直前の下界) / (暫定解 − 直前の下界)。問題ごとの中央値。版・腕・種・スレッドが混ざり、同じ問題の本数は独立でない"""
import subprocess,gzip,re,os,collections,statistics as st
fs=[f for f in subprocess.run(["git","ls-files","analysis"],capture_output=True,text=True).stdout.split("\n") if re.search(r"\.(log|err|out|txt)(\.gz)?$",f) and (m:=re.search(r"_(2026\d{4})",f)) and m[1]>="20261215"]
known={x.replace(".mps","") for x in os.listdir(".miplib_cache")}
R=collections.defaultdict(list)
for f in fs:
    try: s=(gzip.open if f.endswith(".gz") else open)(f,"rt",errors="replace").read()
    except Exception: continue
    if "TREE restart" not in s: continue
    p=max((k for k in known if k in os.path.basename(f)),key=len,default=None)
    if not p: continue
    roots=re.findall(r"cut loop done: .*obj (\S+) -> (\S+)",s)
    for m in re.finditer(r"TRSTAT: due .*?nodes (\d+) .*? lb (\S+) root_lb (\S+) ub (\S+)",s):
        t=s[m.end():]; j=t.find("solve returned"); nx=t.find("TRSTAT: due"); t=t[:nx if nx>0 else None]
        c=re.search(r"restart \d+ \((\d+) of \d+ integer columns newly fixed at the root, (\d+) cuts kept\)",t); r=re.search(r"root LP (-?[\d.]+e-?\d+) \(\d+ iters",t); d=re.search(r"cut loop done: .*obj (\S+) -> (\S+)",t)
        if not(c and r): continue
        lb,ub=float(m[2]),float(m[4]); 
        if not(abs(ub)<1e29) or ub<=lb: continue
        first=float(roots[0][1]) if roots else float(m[3])
        R[p].append(((float(r[1])-lb)/(ub-lb),(float(d[2])-lb)/(ub-lb) if d else None,int(c[1]),int(c[2]),int(m[1]),lb,float(r[1]),first,ub,f))
print(len(R),"問題",sum(map(len,R.values())),"再スタート")
for p,v in sorted(R.items(),key=lambda x:-st.median(a[0] for a in x[1])):
    z=[a[1] for a in v if a[1] is not None]; print(f"{p:28s} n {len(v):4d} 持込LP {st.median(a[0] for a in v):7.3f} ループ後 {st.median(z) if z else float('nan'):7.3f} 固定 {st.median(a[2] for a in v):6.0f} カット {st.median(a[3] for a in v):6.0f} 節 {st.median(a[4] for a in v):7.0f} 例 lb {v[0][5]:.6g} → {v[0][6]:.6g} 初めの根 {v[0][7]:.6g} ub {v[0][8]:.6g}")
