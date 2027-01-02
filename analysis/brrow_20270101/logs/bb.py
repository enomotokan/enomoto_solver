import glob,json,math,re
exec(open("../ba.py").read().split('print("問題')[0])
V={p:v["value"] for p,v in json.load(open("/home/user/enomoto_solver/analysis/rel240c_20261204/solu.json")).items() if v and v.get("kind")=="opt"}
def out(p):
    b,q=R[p,"base"],R[p,"1ervk"]
    if b["status"]==q["status"]=="optimal": return -math.log(q["time"]/b["time"])
    if b["status"]!=q["status"]: return 2 if q["status"]=="optimal" else -2
    o=V.get(p); 
    if o is None or b["root_bound"] is None: return 0
    x,y=abs(o-b["bound"]),abs(o-q["bound"]); return math.log(x/y) if y else 0
def early(p):
    K=rd(p+"_1ervKL"); return K
T=[]
for f in sorted(glob.glob("*_1ervKL")):
    p=f[:-7];K=rd(f);l=open(f).read();g=re.findall(r"^BRROW: nodes (\d+).*shadow_secs (\S+)",l,re.M)
    n,s=int(g[-1][0]),float(g[-1][1]);ov=s/(120-s) if R[p,"base"]["time"]>120 else s/R[p,"base"]["time"]
    # 倍々の点: 測りの数 16,32,64,… のうち最初に条件を満たした所
    sw=None
    for i in range(8,len(K)+1):
        h=K[:i];N=max(2,h[-1][0]);
        g=[]
        for x in h:
            L=x[4]/x[3] if x[3]>0 else 1e9
            g.append((1-r(x))*min(L,math.log(N)))
        if i%8==0 and m(g[i//2:])>math.log(1+ov): sw=(i,N,round(m(g[i//2:]),2));break
    w=[(1-r(x))*min(x[4]/x[3] if x[3]>0 else 1e9,math.log(max(2,x[0]))) for x in K]
    T.append((m(w),out(p)));print(f"{p[:20]:20} 手間比 {ov:.3f} 全体の見込み {m(w):.2f} ln(1+c) {math.log(1+ov):.2f} 直した判断 {sw} 結果(+良) {out(p):+.3f}")
def rank(a): s=sorted(a);return [s.index(x) for x in a]
import statistics as st
print("順位相関", st.correlation(rank([t[0] for t in T]),rank([t[1] for t in T])), "r(8)", )
