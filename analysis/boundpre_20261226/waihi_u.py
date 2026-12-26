"""waihi の目的の列の上限・下限を替えて前処理だけをかけた行の数 (README 1 節)。python3 waihi_u.py"""
import sys; sys.argv=["pre.py","/home/user/es_b","/dev/null","1","-"]
import os; D0 = os.path.dirname(os.path.abspath(__file__)); src=open(D0 + "/pre.py").read().split("with ThreadPoolExecutor")[0]; exec(src)
B=Path(tempfile.mkdtemp()); f=MAIN/".miplib_cache/neos-4532248-waihi.mps"
h=read(f); lp=h.getLp(); c=np.array(lp.col_cost_); J=np.nonzero(c)[0]; j=int(J[0]); print("目的の列",len(J),c[J],lp.col_lower_[j],lp.col_upper_[j],lp.integrality_[j],lp.offset_,lp.sense_, lp.num_row_)
for a,lo,up in (("b722",None,72.2),("b739",None,73.9),("b100",None,100.),("b200",None,200.),("b400",None,400.),("b1000",None,1000.),("c722",15.0,72.2)):
    bound(f,B/f"{a}.mps",lo,up); l=read(B/f"{a}.mps").getLp(); print(a,l.col_lower_[j],l.col_upper_[j],run(B/f"{a}.mps",B/f"{a}.p.mps"),flush=True)
