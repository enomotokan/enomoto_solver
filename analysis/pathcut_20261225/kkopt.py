"""kakapo を MIPLIB の最適解 (3645) で確かめる: python3 kkopt.py <作業場所>
作業場所に kkpre.mps (前処理後の問題の書き出し) と dl/kk.sol.gz (miplib.zib.de の解) を置いておく。列の数と順番は前処理の前後で同じ。
写した解が前処理後の問題で実行可能かは、診断の行 (feasible true) で確かめる。"""
import sys,gzip,highspy
from pathlib import Path
W=sys.argv[1]; R=str(Path(__file__).resolve().parents[2])
sys.path.insert(0,R+"/scripts")
h=highspy.Highs(); h.setOptionValue("output_flag",False); h.readModel(R+"/.miplib_cache/neos-5107597-kakapo.mps"); lp=h.getLp()
v={}
for l in gzip.open(W+"/dl/kk.sol.gz","rt"):
    t=l.split()
    if len(t)>=2 and t[0]!="=obj=": v[t[0]]=float(t[1])
n=list(lp.col_names_); print("元の列",len(n),"解に名前があるもの",sum(k in n for k in v),"/",len(v))
x=[v.get(k,0.0) for k in n]
x=[float(round(a)) if str(lp.integrality_[i]).endswith("kInteger") else a for i,a in enumerate(x)]
open(W+"/kkopt.sol","w").write("\n".join(map(repr,x))+"\n")
h.readModel(W+"/kkpre.mps"); q=h.getLp(); print("前処理後の列",q.num_col_,"費用が同じ列",sum(a==b for a,b in zip(lp.col_cost_,q.col_cost_)))
src=open(R+"/analysis/pathcut_20261225/dbgsol.py").read().split("def one(p)")[0].replace("__file__",repr(R+"/analysis/pathcut_20261225/dbgsol.py"))
sys.argv=["x","/dev/null","1","none"]; exec(src)
def go(a):
    r=ours("neos-5107597-kakapo",{"ENOMOTO_MIP_DEBUG_SOL":W+"/kkopt.sol","ENOMOTO_MIP_INTVUB_CHECK":"1",**ARMS[a]},40); L=r.stderr.splitlines()
    return a,[l for l in L if "reduced objective" in l][:3],"violated",sum("violated by the debug" in l for l in L),[l[:250] for l in L if "violated by the debug" in l][:2],[l[-110:] for l in L if "candidates checked" in l][-1:]
with ThreadPoolExecutor(2) as ex:
    for t in ex.map(go,ARMS): print(t,flush=True)
