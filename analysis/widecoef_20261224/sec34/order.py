"""解く順を変えても道筋が同じか: order.py 種の始め 終わり [r] — 1 つのプロセスで順に (r なら逆順に) 解き、種ごとの状態・値・ノード・LP の反復を出す"""
import sys,os,re,tempfile
f=open('/home/user/enomoto_solver/scripts/lp_fuzz_wide.py').read(); g={'__name__':'x','__file__':'/home/user/enomoto_solver/scripts/lp_fuzz_wide.py'}; exec(compile(f,'w','exec'),g)
a,b=int(sys.argv[1]),int(sys.argv[2]); L=list(range(a,b)); L=L[::-1] if len(sys.argv)>3 else L
os.environ['ENOMOTO_MIP_LOG']='1'; t=tempfile.TemporaryFile(); keep=os.dup(2); os.dup2(t.fileno(),2); out={}
for s in L:
    p=t.tell() if False else os.fstat(t.fileno()).st_size
    r=g['ours'](g['gen'](s,True)); t.seek(p); q=t.read().decode(errors='replace'); t.seek(0,2)
    out[s]=(r[0],repr(r[1]),re.findall(r'lp_iters (\d+)',q),re.findall(r'nodes[ =:]+(\d+)',q)[-3:])
os.dup2(keep,2)
for s in sorted(out): print(s,*out[s])
