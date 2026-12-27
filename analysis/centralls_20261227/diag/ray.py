import highspy,numpy as np,time
D=__import__('os').environ['CLS_DIR']+'/'
h=highspy.Highs(); h.silent(); h.readModel(D+'irish0.mps'); lp=h.getLp(); n,m=lp.num_col_,lp.num_row_
l,u=np.array(lp.col_lower_),np.array(lp.col_upper_); rl,ru=np.array(lp.row_lower_),np.array(lp.row_upper_)
f=lambda v:np.where(np.isfinite(v),0.,v)
open_=~(np.isfinite(l)&np.isfinite(u))
lp.col_lower_=f(l); U=f(u); U[open_&~np.isfinite(u)]=1; lp.col_upper_=U; lp.row_lower_=f(rl); lp.row_upper_=f(ru); lp.col_cost_=-open_.astype(float); lp.integrality_=[]
h.passModel(lp); h.setOptionValue('threads',1); h.setOptionValue('time_limit',60.); h.run(); d=np.array(h.getSolution().col_value)
print(h.modelStatusToString(h.getModelStatus()),'片側だけの列',open_.sum(),'無限に伸ばせる列',(d>1e-6).sum())
a,b=np.loadtxt(D+'c_ef11.txt'),np.loadtxt(D+'c_eif11.txt'); print('unique?',np.median(abs(a-b)),abs(a-b).max(), '伸びる列を除く最大', abs(a-b)[d<=1e-6].max(), '伸びる列の値',np.median(a[d>1e-6]) if (d>1e-6).any() else None,np.median(b[d>1e-6]) if (d>1e-6).any() else None)
