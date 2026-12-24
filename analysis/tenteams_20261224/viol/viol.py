import re,sys
for f in sys.argv[1:]:
    seq=[];cur=[];tot=0
    for l in open(f,errors="replace"):
        m=re.search(r"least violated rows (\d+), found (\w+)",l)
        if m: cur.append("OK" if m[2]=="true" else m[1] if len(m[1])<9 else "-")
        m=re.search(r"presolve: early FJ/Local-MIP.*found (\w+) by (\S+) \(([\d.]+)s, cap ([\d.]+)",l)
        if m: seq.append(" ".join(cur)+f" => {m[1]}:{m[2]} {m[3]}/{m[4]}s"); tot+=float(m[3]); cur=[]
        if "SMT begin" in l:
            m=re.search(r"id=(\d+) parent=M ",l)
            if m: seq.append(f"[{m[1]}]"); cur=[]
    t=re.search(r'"nodes": (\d+), "time": ([\d.]+)',open(f,errors="replace").read())
    print("==",f.split("viol_")[1],"FJ 計 %.1f 秒"%tot,t and (t[1],t[2]),"\n   "," | ".join(seq))
