"""試作 G の数え: python3 heurbudget_count.py ログの一覧のファイル。RHBUDGET の行の後の「dive ran out of budget」と「root heuristic <種>: found/none」を数える (heurbudget.md 1 節)"""
import re,sys,glob,collections,gzip
fs=[l.strip() for l in open(sys.argv[1])]
C=collections.Counter(); ex=collections.defaultdict(list); probs=collections.defaultdict(set)
for f in fs:
    try: L=(gzip.open(f,"rt",errors="replace") if f.endswith(".gz") else open(f,errors="replace")).read().splitlines()
    except: continue
    cur=None; oob=False
    for l in L:
        m=re.search(r"RHBUDGET: (.+?) cap (\d+) iterations \(LP iterations so far ([\d.e+]+)\)",l)
        if m: cur=m.group(1); oob=False; cap=int(m.group(2)); continue
        if cur and "dive ran out of budget" in l: oob=True; continue
        m=re.search(r"root heuristic (.+?): (found|none|stopped)",l)
        if m and cur and m.group(1)==cur:
            k=("pump" if "pump" in cur else "dive",("oob" if oob else "end"),m.group(2))
            C[k]+=1; probs[k].add(re.sub(r"_(ours|def|t1|s[0-9]).*","",f.split("/")[-1])); ex[k].append(f)
            cur=None
for k,v in sorted(C.items()): print(k,v,len(probs[k]))
