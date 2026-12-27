"""root.py の集計: python3 sum.py root.jsonl 。下界の伸び = (終わり − 根の LP) を、最良の既知値 (最小化) までの幅で割る (なければ |下界| で割る)"""
import json, sys, re, math, glob
from statistics import mean
D={}
for l in open(sys.argv[1]):
    d=json.loads(l); D[d["p"],d["v"],d["arm"]]=d
best={}
R="/home/user/enomoto_solver/analysis/frac_20261226/"
for f in glob.glob(R+"res_*.jsonl"):
    for l in open(f):
        try: r=json.loads(l)
        except Exception: continue
        def walk(r):
            p=r.get("problem") or r.get("p"); st=str(r.get("status") or r.get("st") or "")
            o=r.get("objective",r.get("obj"))
            if isinstance(r.get("result"),dict):
                q=r["result"]; st=str(q.get("status") or st); o=q.get("objective",o)
            if p and o is not None and "ptimal" in st and "__x" not in p: best[p.split("__")[0]]=o
        if isinstance(r,dict): walk(r)
P=sorted({k[0] for k in D}); V=["x1","q1","q2"]; A="oabc"
def tie(d,k):
    # 0 回目の選び (最初の行の選び方ごと) の値: o はそのまま、a・b・c は崩した後
    r=[]
    for t in d["tie"][:1]:
        m=re.search(r"exact (\S+) tied (\S+)/(\d+) a (\S+)/(\d+) b (\S+)/(\d+) c (\S+)/(\d+)",t).groups()
        r=[float(m[0])]+[(float(m[i]),int(m[i+1])) for i in (1,3,5,7)]
    return r
# 前処理で出た目的の定数項は当方のログの下界に入らないので、同じ並びの基準の回 (res_os・res_oq) の根の LP の値との差を足して元の目盛りにそろえる
REF={}
for f in ["res_os_t1.jsonl","res_oq_t1.jsonl"]:
    for l in open(R+f):
        r=json.loads(l); p,_,v=r["problem"].partition("__"); v=v or "x1"
        if v in V: REF[p,v]=r["result"].get("root_lp_value")
for (p,v,a),d in D.items():
    if d["end"] is None or REF.get((p,v)) is None: continue
    off=REF[p,v]-d["root"]
    if abs(off)<1e-6*max(1,abs(d["root"])): off=0.0
    d["root"]+=off; d["end"]+=off
    for x in d["rounds"]: x[2]+=off
full=[p for p in P if all((p,v,a) in D for v in V for a in A)]
print("問題",len(P),"全部そろった",len(full),"最良値あり",sum(p in best for p in P))
bad=[(k,D[k]["st"],D[k]["rc"],D[k]["done"][:1]) for k in D if D[k]["end"] is None]
print("根の終わりまで行かなかった",len(bad),sorted({(b[0][0],str(b[3])[:40],b[1]) for b in bad})[:40])
same=0; rows=[]
for p in full:
    if any(D[p,v,a]["end"] is None for v in V for a in A): continue
    e={(v,a):D[p,v,a]["end"] for v in V for a in A}; ro=D[p,"x1","o"]["root"]
    ch={a:sum(D[p,v,a]["rounds"]!=D[p,v,"o"]["rounds"] or e[v,a]!=e[v,"o"] for v in V) for a in "abc"}
    w=min(abs(best[p]-ro),abs(-best[p]-ro)) if p in best else None  # 最大化の問題は符号が逆
    if w is None or abs(w)<1e-9*max(1,abs(ro)): w=max(1.0,abs(ro)); nb="*"
    else: nb=""
    g={a:mean((e[v,a]-ro)/w for v in V) for a in A}; sp={a:(max(e[v,a] for v in V)-min(e[v,a] for v in V))/abs(w) for a in A}
    r1={a:[D[p,v,a]["rounds"][0][2] if D[p,v,a]["rounds"] else None for v in V] for a in A}
    s1={a:((max(r1[a])-min(r1[a]))/abs(w) if None not in r1[a] else None) for a in A}
    t=[tie(D[p,v,"o"],0) for v in V if D[p,v,"o"]["tie"]]
    rows.append((p+nb,ch,g,sp,s1,t))
print("数え",len(rows),"どの形でも変わらない",sum(not any(r[1].values()) for r in rows))
print("%-22s %-10s %-22s | 伸び(平均、最適までの割合) o a b c | 並びの差 o a b c | 0回目の並びの差 o a b c"%("問題","変わった数abc","0回目上位の同点(x1): 点/a/b/c"))
for p,ch,g,sp,s1,t in rows:
    if not any(ch.values()): continue
    print("%-22s %d%d%d "%(p,ch["a"],ch["b"],ch["c"]), " ".join("%.2f"%(x[0] if isinstance(x,tuple) else x) for x in (t[0][1:] if t else [])),"|"," ".join("%.4f"%g[a] for a in A),"|"," ".join("%.4f"%sp[a] for a in A),"|"," ".join("-" if s1[a] is None else "%.4f"%s1[a] for a in A))
for a in "abc":
    ds=[r[2][a]-r[2]["o"] for r in rows if r[1][a] and abs(r[2]["o"])<5]; dp=[r[3][a]-r[3]["o"] for r in rows if r[1][a]]; d1=[r[4][a]-r[4]["o"] for r in rows if r[1][a] and r[4][a] is not None and r[4]["o"] is not None]
    if ds: print(a,"変わる問題",len(ds),"伸びの差 平均 %+.4f 上 %d 下 %d"%(mean(ds),sum(x>1e-4 for x in ds),sum(x<-1e-4 for x in ds)),"| 並びの差の変化 平均 %+.4f 縮む %d 広がる %d"%(mean(dp),sum(x<-1e-4 for x in dp),sum(x>1e-4 for x in dp)),"| 0回目 平均 %+.4f 縮む %d 広がる %d"%(mean(d1),sum(x<-1e-4 for x in d1),sum(x>1e-4 for x in d1)))

# 0 回目の選びの前にもう違うか: 並びで候補の数が違う問題、LP の後の下界が違う問題
def cn(p,v): 
    t=D[p,v,"o"]["tie"]; return (re.search(r"cands (\d+)",t[0]).group(1) if t else None)
nc=[p for p,*_ in rows for p in [p.rstrip("*")] if len({cn(p,v) for v in V})>1]
def r0(p,a): return [D[p,v,a]["rounds"][0][2] for v in V if D[p,v,a]["rounds"]]
def far(x): return len(x)==3 and max(x)-min(x)>1e-6*max(1,abs(x[0]))
sp=[p for p in (r[0].rstrip("*") for r in rows) if far(r0(p,"o"))]
print("0回目の候補の数が並びで違う",len(nc),"0回目の後の下界が並びで違う",len(sp),"うち候補の数も違う",len(set(nc)&set(sp)),"残り",sorted(set(sp)-set(nc)))
for a in "abc": print(a,"で 0 回目の後の下界の差が消えた",[p for p in sp if not far(r0(p,a))], "2 割以上縮んだ",[p for p in sp if max(r0(p,a))-min(r0(p,a))<0.8*(max(r0(p,"o"))-min(r0(p,"o")))])
T={"hybrid":[],"highs":[]}; cut={"hybrid":0,"highs":0}
for (p,v,a),d in D.items():
    if a!="o": continue
    seen=set()
    for t in d["tie"][:3]:
        k=t.split()[0]
        if k in seen: continue
        seen.add(k); m=re.search(r"exact (\S+) tied (\S+)/(\d+) a (\S+)/(\d+) b (\S+)/(\d+) c (\S+)/(\d+)",t).groups(); T[k].append((p,v,float(m[1]),[int(m[i]) for i in (2,4,6,8)],int(re.search(r"cands (\d+)",t).group(1))>int(re.search(r"max (\d+)",t).group(1)),[float(m[i]) for i in (1,3,5,7)]))
from statistics import median
for k,L in T.items(): print(k,"0回目の選び",len(L),"上位の同点の割合 中央",["%.3f"%median(x[5][i] for x in L) for i in range(4)],"平均",["%.3f"%mean(x[5][i] for x in L) for i in range(4)],"候補が上限より多い",sum(x[4] for x in L),"上限の境目をまたぐ同点",[sum(x[3][i]>1 for x in L) for i in range(4)],"またぐ組 10 以上",[sum(x[3][i]>=10 for x in L) for i in range(4)],sorted({x[0] for x in L if x[3][0]>=10}))
