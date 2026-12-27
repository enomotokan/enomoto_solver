"""root.py の集計: python3 sum.py root.jsonl [並び]"""
import json, sys, math
from statistics import mean, median
V=sys.argv[2] if len(sys.argv)>2 else "x1"
D={}
for l in open(sys.argv[1]):
    d=json.loads(l)
    if d["v"]==V: D[d["p"],d["arm"]]=d
P=list(dict.fromkeys(p for p,a in D if a=="o"))
H="irish-electricity bab2 cmflsp50-24-8-8 csched007 neos-2746589-doon germanrr 30n20b8 physiciansched3-3".split()
S58=set(json.load(open("/home/user/enomoto_solver/analysis/pairrow_20261225/sets.json"))["p58"])
def reach(d): return "end" if d["end"] else ("solved" if d["res"] and d["res"]["st"] in("optimal","infeasible") else "cut")
print("並び",V,"問題",len(P),{a:{k:sum(reach(d)==k for (p,b),d in D.items() if b==a) for k in("end","solved","cut")} for a in "oab"})
nor=[p for p in P if not D[p,"o"]["pr"]]; print("丸めを回さない",len(nor),"丸めたが矛盾 0",sum(bool(D[p,"o"]["pr"]) and not any(e["nc"] for e in D[p,"o"]["pr"].values()) for p in P))
def z(d):
    if d["end"] and d["end"][0]!="None": return float(d["end"][0][5:-1])
    if d["res"] and d["res"].get("obj") is not None: return d["last"][0] if d["last"] else d["res"]["obj"]
    return None
for a in "ab":
    for nm,Q in(("全部",P),("P58",[p for p in P if p in S58]),("出にくい 8 問",H)):
        Q=[p for p in Q if (p,a) in D]; E=[p for p in Q if reach(D[p,"o"])!="cut" and reach(D[p,a])!="cut"]
        print("\n==",a,nm,"a/b を回した",len(Q),"両方とも時間内",len(E))
        for k in("rr_main","fp_main","rr_sub","fp_sub"):
            T={}
            for b in("o",a):
                es=[D[p,b]["pr"].get(k) for p in E]; es=[e for e in es if e]
                n=sum(e["n"] for e in es); fx=[mean(e["fix"]) for e in es if e["fix"]]
                T[b]="丸め %d 全部固定 %d (%.1f%%) 矛盾 %d 手間切れ %d 解 %d [解の出た問題 %d] 矛盾までの割合(問題平均) %.3f"%(n,e_:=sum(e["full"] for e in es),100*e_/max(1,n),sum(e["conf"] for e in es),sum(e["cap"] for e in es),sum(e["found"] for e in es),sum(e["found"]>0 for e in es),mean(fx) if fx else float("nan"))
            print(" ",k,"\n    既定",T["o"],"\n   ",a,"  ",T[a])
        has=[(p,z(D[p,"o"]) is not None,z(D[p,a]) is not None) for p in E]
        print("  根の終わりに解あり 既定",sum(h[1] for h in has),a,sum(h[2] for h in has),"増えた",[h[0] for h in has if h[2] and not h[1]],"なくなった",[h[0] for h in has if h[1] and not h[2]])
        B=[];W=[];lg=[]
        for p,x,y in has:
            if x and y:
                u,v=z(D[p,"o"]),z(D[p,a]); r=(v-u)/max(1e-9,abs(u),abs(v)); lg.append(r)
                if r<-1e-6:B.append((p,round(100*r,2)))
                if r>1e-6:W.append((p,round(100*r,2)))
        print("  根の終わりの解 良い",len(B),"悪い",len(W),"差の平均 %.3f%%"%(100*mean(lg)) if lg else "", "\n   良い",sorted(B,key=lambda t:t[1])[:25],"\n   悪い",sorted(W,key=lambda t:-t[1])[:25])
        F=[(p,D[p,"o"]["first"],D[p,a]["first"]) for p in E if D[p,"o"]["first"] and D[p,a]["first"]]
        ch=[f for f in F if f[1][0]!=f[2][0]]
        print("  最初の解の値が変わった",len(ch),[(f[0],f[1],f[2]) for f in ch][:12])
        tk=[math.log(float(D[p,a]["end"][2])/float(D[p,"o"]["end"][2])) for p in E if D[p,"o"]["end"] and D[p,a]["end"]]
        if tk: print("  根までの手間の比の幾何平均 %.4f (%d 問)"%(math.exp(mean(tk)),len(tk)))
        g=[p for p in Q if D[p,"o"]["res"] and D[p,a]["res"] and D[p,"o"]["res"]["st"]=="optimal"==D[p,a]["res"]["st"] and abs(D[p,"o"]["res"]["obj"]-D[p,a]["res"]["obj"])>1e-5*max(1,abs(D[p,"o"]["res"]["obj"]))]
        if g: print("  !! 最適値の食い違い",g)
