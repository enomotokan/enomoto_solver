"""列の和 N = Σ_j x_j の行 (範囲 lo..hi) を足す: python3 sumfix.py 問題 lo hi 出力.mps [int (整数の列 N も作る)]"""
import sys
from mlib import *
p,lo,hi,out=sys.argv[1:5]; h=load(p); a=arrays(h); n=a['n']; J=np.where(a['integ']==1)[0].astype(np.int32)
if len(sys.argv)>5:
    h.addCol(0.0,float(lo),float(hi),0,np.array([],dtype=np.int32),np.array([])); h.changeColIntegrality(n,highspy.HighsVarType.kInteger); h.addRow(0.0,0.0,len(J)+1,np.append(J,n).astype(np.int32),np.append(np.ones(len(J)),-1.0))
else: h.addRow(float(lo),float(hi),len(J),J,np.ones(len(J)))
h.writeModel(out)
