"""bp59 の 17 の解 (HiGHS) を、当方の静的な orbitope の順 (行 = 品目の番号順、列 = 箱 1〜17) の代表に並べ、ENOMOTO_MIP_DEBUG_SOL の形 (1 行 1 値) で書く。
python3 bp59_dbgsol.py 解.npy 前処理後.mps 出力.txt"""
import sys,numpy as np,highspy
x=np.load(sys.argv[1]);nb=18;ni=(len(x)-nb)//nb
h=highspy.Highs();h.setOptionValue('output_flag',False)
h.readModel('/home/user/bp_mps/bp59.mps');lp=h.getLp();nm=lp.col_names_;ix={n:i for i,n in enumerate(nm)}
print(nm[:2],nm[18:22],nm[36:38],nm[-1])
W=x[nb:].reshape(ni,nb) # 品目 i, 箱 b
h.readModel(sys.argv[2]);q=h.getLp();lo=np.array(q.col_lower_);up=np.array(q.col_upper_)
f=[(j,(j-nb)//nb,(j-nb)%nb) for j in range(nb,len(x)) if lo[j]>0.5];print('1 に固定',f, 'y の固定',[(j,lo[j],up[j]) for j in range(nb) if lo[j]==up[j]])
# 固定された品目を含む箱を先頭に
fi,fb=f[0][1],f[0][2];b0=int(np.argmax(W[fi]));cols=[W[:,b] for b in range(nb) if b!=b0]
cols.sort(key=lambda c:tuple(np.delete(c,fi)),reverse=True)
C=cols[:];C.insert(fb,W[:,b0]);W2=np.array(C).T
z=np.concatenate([(W2.sum(0)>0).astype(float),W2.reshape(-1)])
bad=[(j,(j-nb)//nb,(j-nb)%nb,z[j],lo[j],up[j]) for j in range(len(z)) if z[j]<lo[j]-1e-6 or z[j]>up[j]+1e-6];print('境界に反する列',bad[:10],len(bad),'目的',z[:nb].sum())
open(sys.argv[3],'w').write('\n'.join(str(v) for v in z)+'\n')
