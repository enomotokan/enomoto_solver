import sys,os,json
sys.argv=['x','1','0']+sys.argv[1:]
exec(open('/home/user/enomoto_solver/analysis/reorder_20261227/fuzz_reorder.py').read().split('N = int(sys.argv[1])')[0])
seed=int(os.environ['SEED']); lp=gen(seed); q=shuffled(lp,seed) if os.environ.get('SHUF') else lp
if os.environ.get('MODE')=='ref':
    st,ob,x,err=ours(q); json.dump([st,ob,x],open(os.environ['OUT'],'w'))
else:
    st,ob,x,err=ours(q,node_limit=1)
    print(json.dumps([st,ob,x is not None and check_x(q,x,ob)]),'\n'.join(l for l in err.splitlines() if 'START' in l or 'REORDER' in l or 'restart' in l.lower())[:2000])
