"""E2: 整数列の一致。最適 o・根の LP z・E0 の暫定解 i。0-1 の列は 0 が多いので、「1 (0 でない値) の列」の中での一致も出す"""
import numpy as np, highspy, os, sys
R="/home/user/p20"
print("| 問題 | 整数列 | o の非零 | z=o | z=o (o 非零の中) | z 整数 | z 整数の中の誤り | i=o (o 非零の中) | i≠o の列 | RINS 集合 z=i | その中の誤り |\n|---|"+"--:|"*10)
for p in open(R+"/probs.txt").read().split():
    if not os.path.exists(f"{R}/sol/{p}.x") or not os.path.exists(f"{R}/lp/{p}.npz"): continue
    h=highspy.Highs(); h.setOptionValue("output_flag",False); h.readModel(f"{R}/mps/{p}.mps.gz"); lp=h.getLp()
    I=np.array([t!=highspy.HighsVarType.kContinuous for t in lp.integrality_]); o=np.loadtxt(f"{R}/sol/{p}.x")[I]; z=np.load(f"{R}/lp/{p}.npz")["x"]
    if len(z)!=len(I): print(p,"LP なし"); continue
    z=z[I]; e=lambda a,b:np.abs(a-b)<1e-6; nz=np.abs(o)>.5; zi=e(z,np.round(z)); f=f"{R}/logs/e0_{p}.x"; q=lambda v:"%.1f%%"%(100*v)
    r=[p,I.sum(),nz.sum(),q(e(z,o).mean()),q(e(z,o)[nz].mean()),q(zi.mean()),int((zi&~e(z,o)).sum())]
    if os.path.exists(f):
        i=np.round(np.loadtxt(f)[I]); s=e(z,i); r+=[q(e(i,o)[nz].mean()),int((~e(i,o)).sum()),q(s.mean()),int((s&~e(i,o)).sum())]
    print("| "+" | ".join(map(str,r))+" |",flush=True)
