import highspy,sys,glob
L=[l.rstrip('\n').split('\t') for l in open('ed.txt') if l.startswith('DWPRICE')]
bad=0
for i,l in enumerate(L):
    h=highspy.Highs();h.setOptionValue('output_flag',False);h.setOptionValue('mip_rel_gap',0.0);h.readModel(f'd/p{l[1]}.mps');h.run()
    v=h.getInfo().objective_function_value
    f=lambda s: float(s[5:-1]) if s.startswith('Some') else (None if s=='None' else float(s))
    z,b=f(l[5]),f(l[6]);g=float(l[7])
    lb=min(b,(z-g*max(1,abs(z))) if (l[4]=='Optimal' and g>0) else (z if z is not None else b)) if z is not None else b
    if lb>v+1e-6*max(1,abs(v)):
        bad+=1
        if bad<8: print('BAD',l,'highs',v,h.getLp().num_col_,h.getLp().num_row_,h.getLp().offset_)
print('n',len(L),'bad',bad)
