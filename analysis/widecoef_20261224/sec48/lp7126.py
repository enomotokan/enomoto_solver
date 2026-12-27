P='/home/user/enomoto_solver/analysis/highsfix_20261211/fuzz_smallcoef.py'; src=open(P).read(); src=src[:src.index('# 調べ終わった種')]; exec(src)
lp,x0=gen(7126,True); lo,up,c,it,rows,l,u=lp; fx=[0,1,1,1,0]; lo=fx+lo[5:]; up=fx+up[5:]
print('純粋な LP', ours((lo,up,c,[False]*8,rows,l,u),20))
