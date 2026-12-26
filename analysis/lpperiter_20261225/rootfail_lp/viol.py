import highspy,sys
from fractions import Fraction as F
S=__file__.rsplit('/',1)[0]+'/'
for s in ('198','1190','1789'):
    h=highspy.Highs(); h.setOptionValue('output_flag',False); h.setOptionValue('threads',1); h.readModel(S+f's{s}.mps'); lp=h.getLp(); h.run()
    x=[F(v) for v in h.getSolution().col_value]; a=lp.a_matrix_
    act=[F(0)]*lp.num_row_; mag=[0.0]*lp.num_row_
    for j in range(lp.num_col_):
        for k in range(a.start_[j],a.start_[j+1]):
            i=a.index_[k]; t=F(a.value_[k])*x[j]; act[i]+=t; mag[i]=max(mag[i],abs(float(t)))
    out=[]
    for i in range(lp.num_row_):
        lo,up=lp.row_lower_[i],lp.row_upper_[i]
        v=max(float(F(lo)-act[i]) if abs(lo)<1e29 else -1e99, float(act[i]-F(up)) if abs(up)<1e29 else -1e99)
        if v>1e-9: out.append((i,'%.2e'%v,'項の最大 %.1e'%mag[i],'比 %.1e'%(v/max(mag[i],1))))
    cv=max(max(lp.col_lower_[j]-float(x[j]),float(x[j])-lp.col_upper_[j]) for j in range(lp.num_col_))
    print(s,h.modelStatusToString(h.getModelStatus()),'列の違反 %.1e'%cv,'行の違反 >1e-9:',out)
    nar=[(lp.col_names_[j],'%.2e'%(lp.col_upper_[j]-lp.col_lower_[j]),'%.2e'%abs(lp.col_lower_[j])) for j in range(lp.num_col_) if 0<lp.col_upper_[j]-lp.col_lower_[j]<1e-3]
    print('  幅 1e-3 未満の列',nar)
