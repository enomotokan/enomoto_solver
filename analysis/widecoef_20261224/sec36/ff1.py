"""fuzz_frac.py の種を 1 つ解く: ff1.py 種"""
import sys
P='/home/user/enomoto_solver/analysis/infeas_20261224/fuzz_frac.py'; g={'__name__':'x'}; exec(compile(open(P).read(),P,'exec'),g)
up,it,x0,c,rows=g['gen'](int(sys.argv[1])); r=g['ours'](up,it,c,rows); print('ANS',r[0],r[1])
