import sys
s=int(sys.argv[1]); v=sys.argv[2]; P='/home/user/enomoto_solver/analysis/highsfix_20261211/fuzz_smallcoef.py'; src=open(P).read(); src=src[:src.index('# 調べ終わった種')]; exec(src)
lp,x0=gen(s,True); st,z,x=ours(lp,20); print('ANS',s,v,st,z,'x0の値',sum(a*b for a,b in zip(lp[2],x0)),'HiGHS',highs(lp)[1] if v=='既定' else '')
