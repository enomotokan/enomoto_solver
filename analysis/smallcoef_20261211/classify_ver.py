"""fuzz_smallcoef の食い違いを「許容誤差の境目の差」と「本当に解を捨てた誤り」に分ける: python classify.py ログ
各種で、作った点 x0 (厳密に実行可能) の目的値、比べ先 (PYTHONPATH の highspy) と当方の解の目的値と最大の相対違反 (行の尺度 max(|右辺|, Σ|a_j x_j|) で割る。
1+|右辺| で割ると係数の小さい行 (Σ|a x| が 3e-5) の違反 1e-11 を 1e-11 と小さく見て、許容の境目の差を本物の誤答に数えた: 種 852) を出す。
判定 (当方の側):
- INF-GENUINE: 当方が実行不能と答え、行を相対 1e-9 緩めた問題でも実行不能 (x0 はその余裕で満たすので、余裕のある実行可能点を捨てている)。
- INF-EDGE: 当方が実行不能と答えるが、相対 1e-9 緩めると解ける。
- VAL-GENUINE: 当方の値より良い点で、相対違反 1e-9 以下のもの (x0 か比べ先の解) がある。
- VAL-EDGE: 当方より良い点は相対違反 1e-9 を越える (許容誤差を使った点) だけ。
- OURS-BETTER: 当方の値が比べ先より良い (当方の解の違反を併記)。"""
import os, re, sys, subprocess, json
SP = os.environ.get("SP", "/tmp")
CODE = r'''
import sys, json; s=int(sys.argv[1]); mode=sys.argv[2]; sys.argv=[sys.argv[0],"0"]
import fuzz_smallcoef as F
lp, x0 = F.gen(s, True)
lo,up,c,it,rows,rlo,rup = lp
if mode.endswith("relax"):
    t=1e-9
    rlo=[l - t*(1+abs(l)) if l>-F.inf else l for l in rlo]; rup=[u + t*(1+abs(u)) if u<F.inf else u for u in rup]
    lp=(lo,up,c,it,rows,rlo,rup)
def viol(x):
    if x is None: return None
    v=0.0
    for j in range(len(x)):
        v=max(v, (lo[j]-x[j])/(1+abs(lo[j])), (x[j]-up[j])/(1+abs(up[j])), abs(x[j]-round(x[j])) if it[j] else 0)
    for r,l,u in zip(rows,rlo,rup):
        a=sum(q*x[j] for j,q in r)
        # 行の尺度: 右辺と項の絶対値の和の大きい方 (1 を足さない。係数の小さい行の違反を小さく見ないため)
        sc=max(abs(l) if l>-F.inf else 0.0, abs(u) if u<F.inf else 0.0, sum(abs(q*x[j]) for j,q in r), 1e-300)
        if l>-F.inf: v=max(v,(l-a)/sc)
        if u<F.inf: v=max(v,(a-u)/sc)
    return v
obj=lambda x: sum(cc*xx for cc,xx in zip(c,x))
if mode.startswith("hs"):
    import highspy
    h=highspy.Highs(); h.setOptionValue("output_flag",False); h.setOptionValue("mip_rel_gap",1e-9); K=highspy.kHighsInf
    for j in range(len(lo)):
        h.addVar(lo[j],up[j]); h.changeColCost(j,c[j])
        if it[j]: h.changeColIntegrality(j,highspy.HighsVarType.kInteger)
    for r,l,u in zip(rows,rlo,rup): h.addRow(l if l>-F.inf else -K,u if u<F.inf else K,len(r),[a for a,_ in r],[b for _,b in r])
    h.run(); st=h.modelStatusToString(h.getModelStatus()); x=list(h.getSolution().col_value) if st=="Optimal" else None
else:
    st,_,x=F.ours(lp)
print("J"+json.dumps({"st":st,"obj":obj(x) if x else None,"viol":viol(x),"x0obj":obj(x0),"x0viol":viol(x0)}))
'''
one = os.path.join(SP, "classify_one.py"); open(one, "w").write(CODE)
env0 = {k: v for k, v in os.environ.items() if not k.startswith("ENOMOTO_")}
env0.update(ENOMOTO_MIP_THREADS=os.environ.get("T", "1"), ENOMOTO_MIP_REL_GAP="1e-9")
env0["PYTHONPATH"] = os.environ.get("OURS", os.getcwd()) + ":" + os.path.join(os.getcwd(), "analysis/highsfix_20261211")
def run(s, mode):
    e = dict(env0)
    if mode.startswith("hs"): e["PYTHONPATH"] = "/root/hs116:" + env0["PYTHONPATH"]
    try:
        r = subprocess.run([sys.executable, one, str(s), mode], capture_output=True, text=True, env=e, timeout=900)
    except subprocess.TimeoutExpired:
        return {"st": "timeout"}
    for l in r.stdout.splitlines():
        if l.startswith("J"): return json.loads(l[1:])
    return {"st": "crash"}
seeds = sorted({int(m.group(2)) for l in open(sys.argv[1]) for m in [re.match(r"^(BAD|REFBAD) (\d+)", l)] if m})
cnt = {}
for s in seeds:
    hs, us = run(s, "hs"), run(s, "ours")
    rel = 1e-6
    better = lambda a, b: a is not None and b is not None and a < b - rel * (1 + abs(b))
    if us["st"] == "infeasible":
        cl = "INF-GENUINE" if run(s, "oursrelax")["st"] == "infeasible" else "INF-EDGE"
    elif us["st"] != "optimal":
        cl = "OTHER"
    else:
        good = [o for o, v in ((us["x0obj"], us["x0viol"]), (hs.get("obj"), hs.get("viol"))) if o is not None and v is not None and v <= 1e-9]
        anyb = [o for o in (us["x0obj"], hs.get("obj")) if o is not None]
        if any(better(o, us["obj"]) for o in good): cl = "VAL-GENUINE"
        elif any(better(o, us["obj"]) for o in anyb): cl = "VAL-EDGE"
        elif hs.get("obj") is not None and better(us["obj"], hs["obj"]): cl = "OURS-BETTER"
        else: cl = "SAME"
    cnt[cl] = cnt.get(cl, 0) + 1
    print(f"{s} {cl} hs={hs.get('st')} {hs.get('obj')} viol={hs.get('viol')} | ours={us.get('st')} {us.get('obj')} viol={us.get('viol')} | x0obj={us.get('x0obj')} x0viol={us.get('x0viol')}", flush=True)
print("COUNT", cnt)
