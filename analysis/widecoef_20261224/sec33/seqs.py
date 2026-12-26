"""種を順に解き、最後の種の印字だけ残す: seqs.py 種..."""
import sys,os
f=open('/home/user/enomoto_solver/scripts/lp_fuzz_wide.py').read(); g={'__name__':'x','__file__':'/home/user/enomoto_solver/scripts/lp_fuzz_wide.py'}; exec(compile(f,'w','exec'),g)
for i,s in enumerate(sys.argv[1:]):
    if i==len(sys.argv)-2: print('=====LAST',file=sys.stderr,flush=True)
    r=g['ours'](g['gen'](int(s),True))
print('ANS',r[0],r[1])
