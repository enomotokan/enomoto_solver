"""広い係数の種を 1 つ解いて、状態・値・ノード・秒を出す: w1.py 種 [秒] [show]"""
import sys,time
f=open('/home/user/enomoto_solver/scripts/lp_fuzz_wide.py').read(); g={'__name__':'x','__file__':'/home/user/enomoto_solver/scripts/lp_fuzz_wide.py'}; exec(compile(f,'w','exec'),g)
lp=g['gen'](int(sys.argv[1]),True)
if sys.argv[-1]=='show': print(lp); sys.exit()
t=time.time(); r=g['ours'](lp); print('ANS',r[0],r[1],round(time.time()-t,2))
