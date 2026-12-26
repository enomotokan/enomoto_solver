"""箱詰めの MPS (bp・bp2) の真の値を専用の全探索 (bpx.rs) で求め、bp_true.json に足す。python3 bpx.py 秒の上限 bpx の置き場 MPS の置き場 問題..."""
import sys,subprocess,highspy,json,re,numpy as np
from pathlib import Path
F=Path(__file__).with_name('bp_true.json');T=json.loads(F.read_text()) if F.exists() else {}
for p in sys.argv[4:]:
    if p in T: continue
    h=highspy.Highs();h.setOptionValue("output_flag",False);h.readModel(f"{sys.argv[3]}/{p}.mps");l=h.getLp();A=l.a_matrix_
    st,ix,vl=map(np.array,(A.start_,A.index_,A.value_));rows={}
    for j in range(l.num_col_):
        for q in range(st[j],st[j+1]): rows.setdefault(ix[q],[]).append((j,vl[q]))
    r=next(r for i,r in sorted(rows.items()) if any(v<-1 for _,v in r));w=[int(v) for _,v in r if v>0];c=int(-min(v for _,v in r))
    o=subprocess.run([sys.argv[2],],input=' '.join(map(str,[c,int(sys.argv[1])]+w)),capture_output=True,text=True).stdout
    m=re.search(r'K=(\d+) 入る \(検算済み\)',o)
    if m: T[p]=int(m[1])
    else: print(p,o.replace('\n',' | '),flush=True)
F.write_text(json.dumps(T,indent=0)+'\n');print(len(T))
